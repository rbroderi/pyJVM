// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
//! The procedural macros of the `pyjvm` crate (ticket Q2 E5, designs D4, D6, D9, D10 of `work/q2_plan.md`). Use them
//! through `pyjvm::prelude`; the generated code names `::pyjvm`.
//!
//! * `#[pyfunction]` keeps the function as written and adds, next to it, a hidden module of the same name holding a
//!   direct-path `extern "C"` function (design D6) and the function's table entry (`__PYJVM_DEF`): its Python name,
//!   its D4 signature string (from the written parameter types and `#[pyjvm(signature = (...))]`) and its `///` doc.
//! * `#[pymodule]` keeps the function and adds the module's init symbol `pyjvm_ext_init_<module>` (design D5).
//! * `wrap_pyfunction!(f, m)` names `f`'s table entry; `create_exception!(module, Name, Base[, "doc"])` defines a
//!   module exception type.
//! * `#[pyclass]` and `#[pymethods]` exist only to say that pyjvm 0.1 has no classes (design D10).
//!
//! Everything pyjvm 0.1 does not support is a compile error at the offending span, naming the feature and
//! "pyjvm 0.1"; no option is accepted and ignored.

mod sig;

use proc_macro::TokenStream;
use proc_macro2::{Span, TokenStream as TokenStream2};
use quote::{format_ident, quote};
use sig::{Base, Item, Param, Ret, Scalar};
use syn::ext::IdentExt;
use syn::parse::{ParseStream, Parser};
use syn::spanned::Spanned;
use syn::{Attribute, Expr, FnArg, Ident, ItemFn, LitByteStr, LitStr, Pat, Token};

// ---- options: #[pyjvm(name = "...", signature = (...))] ---------------------------------------------------------------

/// One item of `signature = (...)` as written.
enum SigItem {
    Slash,
    Star,
    Param { name: Ident, default: Option<Expr> },
}

#[derive(Default)]
struct Options {
    name: Option<LitStr>,
    signature: Option<(Span, Vec<SigItem>)>,
}

fn parse_sig_items(input: ParseStream) -> syn::Result<Vec<SigItem>> {
    let mut items = Vec::new();
    while !input.is_empty() {
        if input.peek(Token![/]) {
            input.parse::<Token![/]>()?;
            items.push(SigItem::Slash);
        } else if input.peek(Token![*]) {
            let star: Token![*] = input.parse()?;
            if input.peek(Token![*]) {
                let span = star.span().join(input.span()).unwrap_or(star.span());
                return Err(syn::Error::new(span, "`**kwargs` is not supported in pyjvm 0.1"));
            }
            if input.peek(Ident::peek_any) {
                let name = input.call(Ident::parse_any)?;
                let span = star.span().join(name.span()).unwrap_or(name.span());
                let text = if name == "args" {
                    "`*args` is not supported in pyjvm 0.1".to_string()
                } else {
                    format!("`*{name}` (`*args`) is not supported in pyjvm 0.1")
                };
                return Err(syn::Error::new(span, text));
            }
            items.push(SigItem::Star);
        } else {
            let name = input.call(Ident::parse_any)?;
            let default = if input.peek(Token![=]) {
                input.parse::<Token![=]>()?;
                Some(input.parse::<Expr>()?)
            } else {
                None
            };
            items.push(SigItem::Param { name, default });
        }
        if input.is_empty() {
            break;
        }
        input.parse::<Token![,]>()?;
    }
    Ok(items)
}

fn parse_options(input: ParseStream, opts: &mut Options, allow_signature: bool) -> syn::Result<()> {
    while !input.is_empty() {
        let key = input.call(Ident::parse_any)?;
        match key.to_string().as_str() {
            "name" => {
                input.parse::<Token![=]>()?;
                let value: LitStr = input.parse()?;
                if opts.name.is_some() {
                    return Err(syn::Error::new(key.span(), "`name` is given twice"));
                }
                opts.name = Some(value);
            }
            "signature" if allow_signature => {
                input.parse::<Token![=]>()?;
                let content;
                syn::parenthesized!(content in input);
                let items = parse_sig_items(&content)?;
                if opts.signature.is_some() {
                    return Err(syn::Error::new(key.span(), "`signature` is given twice"));
                }
                opts.signature = Some((key.span(), items));
            }
            other => {
                let known = if allow_signature { "`name` and `signature`" } else { "`name`" };
                return Err(syn::Error::new(
                    key.span(),
                    format!("unknown option `{other}`: pyjvm 0.1 knows {known} here"),
                ));
            }
        }
        if input.is_empty() {
            break;
        }
        input.parse::<Token![,]>()?;
    }
    Ok(())
}

/// Moves the `#[pyjvm(...)]` attributes into `opts` (removing them); `#[pyo3(...)]` is an error.
fn take_options(attrs: &mut Vec<Attribute>, opts: &mut Options, allow_signature: bool) -> syn::Result<()> {
    let mut kept = Vec::with_capacity(attrs.len());
    for attr in attrs.drain(..) {
        if attr.path().is_ident("pyo3") {
            return Err(syn::Error::new_spanned(
                &attr,
                "`#[pyo3(...)]` is not supported: pyjvm 0.1 reads these options from `#[pyjvm(...)]`",
            ));
        }
        if attr.path().is_ident("pyjvm") {
            attr.parse_args_with(|input: ParseStream| parse_options(input, opts, allow_signature))?;
            continue;
        }
        kept.push(attr);
    }
    *attrs = kept;
    Ok(())
}

/// The `///` comments: one line each, the first space removed, joined with newlines; None without any.
fn doc_text(attrs: &[Attribute]) -> syn::Result<Option<String>> {
    let mut lines = Vec::new();
    for attr in attrs {
        if !attr.path().is_ident("doc") {
            continue;
        }
        let syn::Meta::NameValue(nv) = &attr.meta else { continue };
        let Expr::Lit(syn::ExprLit { lit: syn::Lit::Str(s), .. }) = &nv.value else {
            return Err(syn::Error::new_spanned(attr, "pyjvm 0.1 reads only literal doc comments"));
        };
        let text = s.value();
        lines.push(text.strip_prefix(' ').map(str::to_string).unwrap_or(text));
    }
    if lines.is_empty() {
        return Ok(None);
    }
    let doc = lines.join("\n");
    if doc.contains('\0') {
        return Err(syn::Error::new_spanned(&attrs[0], "a doc comment may not contain a NUL character"));
    }
    Ok(Some(doc))
}

fn c_bytes(text: &str, span: Span) -> LitByteStr {
    let mut bytes = text.as_bytes().to_vec();
    bytes.push(0);
    LitByteStr::new(&bytes, span)
}

fn opt_doc(doc: &Option<String>, span: Span) -> TokenStream2 {
    match doc {
        Some(d) => {
            let lit = c_bytes(d, span);
            quote!(::core::option::Option::Some({
                let __d: &'static [::core::primitive::u8] = #lit;
                __d
            }))
        }
        None => quote!(::core::option::Option::None),
    }
}

/// The Python name: `name = "..."` or the Rust identifier.
fn py_name(opts: &Options, ident: &Ident, what: &str) -> syn::Result<String> {
    let (name, span) = match &opts.name {
        Some(lit) => (lit.value(), lit.span()),
        None => (ident.unraw().to_string(), ident.span()),
    };
    if !sig::is_py_name(&name) {
        return Err(syn::Error::new(
            span,
            format!("`{name}` is not a {what} name pyjvm 0.1 accepts (ASCII letters, digits and `_`, not starting with a digit)"),
        ));
    }
    Ok(name)
}

fn check_plain_fn(func: &ItemFn, what: &str) -> syn::Result<()> {
    let s = &func.sig;
    if let Some(t) = &s.asyncness {
        return Err(syn::Error::new_spanned(t, format!("an `async` {what} is not supported in pyjvm 0.1")));
    }
    if let Some(t) = &s.unsafety {
        return Err(syn::Error::new_spanned(t, format!("an `unsafe` {what} is not supported in pyjvm 0.1")));
    }
    if let Some(abi) = &s.abi {
        return Err(syn::Error::new_spanned(abi, format!("a {what} must be a plain Rust fn (no `extern`)")));
    }
    if let Some(v) = &s.variadic {
        return Err(syn::Error::new_spanned(v, format!("a variadic {what} is not supported in pyjvm 0.1")));
    }
    if what == "#[pyfunction]" {
        // its reference arguments live in the runtime's per-call arena: a lifetime parameter (`'a: 'static` above
        // all) could let the function keep one past the call
        if let Some(p) = s.generics.params.iter().find(|p| matches!(p, syn::GenericParam::Lifetime(_))) {
            return Err(syn::Error::new_spanned(
                p,
                "a lifetime parameter on a #[pyfunction] is not supported in pyjvm 0.1: its arguments are valid only \
                 during the call, so write `&str` or `&[u8]` without a lifetime",
            ));
        }
    }
    if let Some(p) = s.generics.params.iter().find(|p| !matches!(p, syn::GenericParam::Lifetime(_))) {
        return Err(syn::Error::new_spanned(p, format!("a generic {what} is not supported in pyjvm 0.1")));
    }
    if let Some(w) = &s.generics.where_clause {
        return Err(syn::Error::new_spanned(w, format!("a `where` clause on a {what} is not supported in pyjvm 0.1")));
    }
    Ok(())
}

// ---- #[pyfunction] ------------------------------------------------------------------------------------------------------

/// Turns a Rust function into a Python function of a `#[pymodule]` (direct call path, design D6).
///
/// Parameter types: `i8`..`i64`, `isize`, `u8`..`u64`, `usize`, `f32`, `f64`, `bool`, `&str`, `String`, `&[u8]`,
/// `Vec<u8>` (bytes), `Vec<T>` of an integer or float type, and `Option` of any of these. Results: the owned forms,
/// `()`, and `PyResult<T>` (a function that can raise). Options: `#[pyjvm(signature = (a, /, b = 1, *, c = None))]`
/// and `#[pyjvm(name = "...")]`.
#[proc_macro_attribute]
pub fn pyfunction(attr: TokenStream, item: TokenStream) -> TokenStream {
    let mut func = match syn::parse::<ItemFn>(item) {
        Ok(f) => f,
        Err(e) => return e.to_compile_error().into(),
    };
    match expand_pyfunction(attr.into(), &mut func) {
        Ok(out) => out.into(),
        Err(e) => {
            let err = e.to_compile_error();
            func.attrs.retain(|a| !a.path().is_ident("pyjvm") && !a.path().is_ident("pyo3"));
            quote!(#func #err).into()
        }
    }
}

fn param_ident(arg: &FnArg) -> syn::Result<(Ident, &syn::Type)> {
    match arg {
        FnArg::Receiver(r) => Err(syn::Error::new_spanned(
            r,
            "a #[pyfunction] cannot take `self`: methods need `#[pymethods]`, which pyjvm 0.1 does not have",
        )),
        FnArg::Typed(pt) => match &*pt.pat {
            Pat::Ident(pi) if pi.by_ref.is_none() && pi.subpat.is_none() => Ok((pi.ident.clone(), &pt.ty)),
            other => Err(syn::Error::new_spanned(other, "a #[pyfunction] parameter must be a plain name (pyjvm 0.1)")),
        },
    }
}

fn expand_pyfunction(attr: TokenStream2, func: &mut ItemFn) -> syn::Result<TokenStream2> {
    let mut opts = Options::default();
    if !attr.is_empty() {
        (|input: ParseStream| parse_options(input, &mut opts, true)).parse2(attr)?;
    }
    take_options(&mut func.attrs, &mut opts, true)?;
    check_plain_fn(func, "#[pyfunction]")?;
    let fn_ident = func.sig.ident.clone();
    let name = py_name(&opts, &fn_ident, "function")?;
    let doc = doc_text(&func.attrs)?;

    let mut params = Vec::new();
    let mut idents = Vec::new();
    for arg in &func.sig.inputs {
        let (ident, ty) = param_ident(arg)?;
        let pname = ident.unraw().to_string();
        if !sig::is_py_name(&pname) {
            return Err(syn::Error::new_spanned(&ident, format!("`{pname}` is not a parameter name pyjvm 0.1 accepts")));
        }
        params.push(Param { name: pname, ty: sig::param_type(ty)?, default: None });
        idents.push(ident);
    }
    let ret = sig::return_type(&func.sig.output)?;

    let items = match opts.signature.take() {
        None => (0..params.len()).map(Item::Param).collect::<Vec<_>>(),
        Some((span, written)) => signature_items(span, written, &mut params, &name)?,
    };
    let signature = sig::signature_string(&items, &params, &ret);
    Ok(generate_function(func, &fn_ident, &name, &doc, &signature, &params, &ret))
}

/// Matches `signature = (...)` against the function's parameters (every one once, in order), fills in the defaults
/// and checks Python's ordering rules.
fn signature_items(span: Span, written: Vec<SigItem>, params: &mut [Param], fname: &str) -> syn::Result<Vec<Item>> {
    let mut items = Vec::new();
    let mut next = 0usize;
    let expected = params.iter().map(|p| p.name.as_str()).collect::<Vec<_>>().join(", ");
    let order_error = |span: Span| {
        syn::Error::new(span, format!("the signature must name the parameters of `{fname}` once each, in order: `{expected}`"))
    };
    for item in written {
        match item {
            SigItem::Slash => items.push(Item::Slash),
            SigItem::Star => items.push(Item::Star),
            SigItem::Param { name, default } => {
                let pname = name.unraw().to_string();
                if next >= params.len() || params[next].name != pname {
                    return Err(order_error(name.span()));
                }
                if let Some(expr) = default {
                    let value = sig::default_value(&expr, &pname)?;
                    let text = sig::default_text(&value, &params[next].ty, &pname)
                        .map_err(|m| syn::Error::new_spanned(&expr, format!("{m} (pyjvm 0.1)")))?;
                    params[next].default = Some(text);
                }
                items.push(Item::Param(next));
                next += 1;
            }
        }
    }
    if next != params.len() {
        return Err(order_error(span));
    }
    sig::check_order(&items, params).map_err(|m| syn::Error::new(span, format!("bad signature for `{fname}`: {m}")))?;
    Ok(items)
}

fn scalar_type(s: Scalar) -> TokenStream2 {
    let id = format_ident!("{}", s.name());
    quote!(::core::primitive::#id)
}

/// The C parameters of one argument (design D6's expansion) and the expression that makes its Rust value.
fn argument_glue(i: usize, p: &Param, fname: &str) -> (Vec<TokenStream2>, TokenStream2) {
    let v = format_ident!("__pyjvm_a{}", i);
    let ptr = format_ident!("__pyjvm_a{}_ptr", i);
    let len = format_ident!("__pyjvm_a{}_len", i);
    let present = format_ident!("__pyjvm_a{}_present", i);
    let pname = &p.name;
    let bad = quote!(return ::pyjvm::__private::bad_arg(#fname, #pname));
    let slice = |elem: TokenStream2| {
        (
            vec![quote!(#ptr: *const #elem), quote!(#len: ::core::primitive::usize)],
            // SAFETY: design D6: for a present argument the runtime passes `len` initialised elements at an aligned,
            // non-null pointer, valid until this call returns; `slice_arg` checks the pointer and never reads
            // anything for length 0.
            quote!(match unsafe { ::pyjvm::__private::slice_arg::<#elem>(#ptr, #len, &__pyjvm_scope) } {
                ::core::option::Option::Some(__s) => __s,
                ::core::option::Option::None => #bad,
            }),
        )
    };
    let (mut cparams, expr) = match p.ty.base {
        Base::Scalar(s) => {
            let t = scalar_type(s);
            (vec![quote!(#v: #t)], quote!(#v))
        }
        Base::Bool => (vec![quote!(#v: ::core::primitive::u8)], quote!((#v != 0))),
        Base::Str | Base::String => {
            let (cp, _) = slice(quote!(::core::primitive::u8));
            // SAFETY: as for `slice_arg`; and the runtime passes a `str` as UTF-8 made by its own encoder, which
            // refuses lone surrogates before the call (designs D6 and D7), so the bytes are valid UTF-8.
            let s = quote!(match unsafe { ::pyjvm::__private::str_arg(#ptr, #len, &__pyjvm_scope) } {
                ::core::option::Option::Some(__s) => __s,
                ::core::option::Option::None => #bad,
            });
            if p.ty.base == Base::String {
                (cp, quote!(::std::string::String::from(#s)))
            } else {
                (cp, s)
            }
        }
        Base::Bytes => slice(quote!(::core::primitive::u8)),
        Base::ByteVec => {
            let (cp, s) = slice(quote!(::core::primitive::u8));
            (cp, quote!(<[::core::primitive::u8]>::to_vec(#s)))
        }
        Base::Vec(sc) => {
            let t = scalar_type(sc);
            let (cp, s) = slice(t.clone());
            (cp, quote!(<[#t]>::to_vec(#s)))
        }
    };
    if p.ty.opt {
        cparams.insert(0, quote!(#present: ::core::primitive::u8));
        // the pointer of an absent argument is never looked at (it is null, with length 0)
        let expr = quote!(if #present != 0 { ::core::option::Option::Some(#expr) } else { ::core::option::Option::None });
        return (cparams, expr);
    }
    (cparams, expr)
}

/// The C out parameters of a result (design D6) and the statements that store `__pyjvm_v` and return 0.
fn result_glue(ret: &Ret) -> (Vec<TokenStream2>, TokenStream2) {
    let Some(ty) = ret.ty else {
        return (vec![], quote!({ let () = __pyjvm_v; 0 }));
    };
    let (out, store, clear) = match ty.base {
        Base::Scalar(s) => {
            let t = scalar_type(s);
            (quote!(__pyjvm_out: *mut #t), quote!({ unsafe { __pyjvm_out.write(__pyjvm_x) }; 0 }), quote!({}))
        }
        Base::Bool => (
            quote!(__pyjvm_out: *mut ::core::primitive::u8),
            quote!({
                let __b: ::core::primitive::bool = __pyjvm_x;
                unsafe { __pyjvm_out.write(__b as ::core::primitive::u8) };
                0
            }),
            quote!({}),
        ),
        Base::String | Base::ByteVec | Base::Vec(_) | Base::Str | Base::Bytes => {
            let vec = match ty.base {
                Base::String | Base::Str => quote!(::std::string::String::into_bytes(__pyjvm_x)),
                Base::Vec(s) => {
                    let t = scalar_type(s);
                    quote!({ let __v: ::std::vec::Vec<#t> = __pyjvm_x; __v })
                }
                _ => quote!({ let __v: ::std::vec::Vec<::core::primitive::u8> = __pyjvm_x; __v }),
            };
            (
                quote!(__pyjvm_out: *mut ::pyjvm::__private::PjBuf),
                // SAFETY: design D6: the runtime passes a writable out cell for the result.
                quote!(unsafe { ::pyjvm::__private::put_vec(__pyjvm_out, #vec) }),
                quote!(unsafe { ::pyjvm::__private::put_empty(__pyjvm_out) }),
            )
        }
    };
    if ty.opt {
        let outs = vec![quote!(__pyjvm_out_present: *mut ::core::primitive::u8), out];
        let body = quote!(match __pyjvm_v {
            ::core::option::Option::Some(__pyjvm_x) => {
                unsafe { __pyjvm_out_present.write(1) };
                #store
            }
            ::core::option::Option::None => {
                unsafe { __pyjvm_out_present.write(0) };
                #clear;
                0
            }
        });
        return (outs, body);
    }
    (vec![out], quote!({ let __pyjvm_x = __pyjvm_v; #store }))
}

fn generate_function(
    func: &ItemFn,
    fn_ident: &Ident,
    name: &str,
    doc: &Option<String>,
    signature: &str,
    params: &[Param],
    ret: &Ret,
) -> TokenStream2 {
    let span = fn_ident.span();
    let vis = &func.vis;
    let mut cparams = Vec::new();
    let mut lets = Vec::new();
    let mut args = Vec::new();
    for (i, p) in params.iter().enumerate() {
        let (cp, expr) = argument_glue(i, p, name);
        cparams.extend(cp);
        let v = format_ident!("__pyjvm_arg{}", i);
        lets.push(quote!(let #v = #expr;));
        args.push(v);
    }
    let (outs, store) = result_glue(ret);
    cparams.extend(outs);
    let call = if ret.raises {
        quote!(match super::#fn_ident(#(#args),*) {
            ::core::result::Result::Ok(__pyjvm_v) => #store,
            ::core::result::Result::Err(__pyjvm_e) => ::pyjvm::__private::raise(__pyjvm_e),
        })
    } else {
        quote!({ let __pyjvm_v = super::#fn_ident(#(#args),*); #store })
    };
    let name_lit = c_bytes(name, span);
    let sig_lit = c_bytes(signature, span);
    let doc_tokens = opt_doc(doc, span);
    quote! {
        #func

        #[doc(hidden)]
        #[allow(non_snake_case, non_camel_case_types, non_upper_case_globals, unused_parens, unused_braces,
                unused_unsafe, clippy::all)]
        #vis mod #fn_ident {
            /// The direct-path entry point (design D6). Called only by the pyJVM runtime, with the arguments the
            /// signature string `__PYJVM_DEF.signature` describes.
            pub unsafe extern "C" fn __pyjvm_call(#(#cparams),*) -> ::core::primitive::i32 {
                // a panic must not unwind into the runtime: it becomes a SystemError (with `panic = "abort"` the
                // process aborts, as Rust's own default for a panic in an `extern "C"` function)
                let __pyjvm_body = || -> ::core::primitive::i32 {
                    // the arguments borrow this local, so none of them can outlive the call (never `'static`)
                    let __pyjvm_scope = ::pyjvm::__private::CallScope::new();
                    #(#lets)*
                    #call
                };
                match ::std::panic::catch_unwind(::std::panic::AssertUnwindSafe(__pyjvm_body)) {
                    ::core::result::Result::Ok(__pyjvm_status) => __pyjvm_status,
                    ::core::result::Result::Err(_) => ::pyjvm::__private::panicked(#name),
                }
            }

            /// The table entry of this function (`wrap_pyfunction!` hands it to the module).
            pub static __PYJVM_DEF: ::pyjvm::__private::FunctionDef = ::pyjvm::__private::FunctionDef {
                name: #name_lit,
                signature: #sig_lit,
                doc: #doc_tokens,
                ptr: __pyjvm_call as *const ::core::ffi::c_void,
            };
        }
    }
}

// ---- #[pymodule] --------------------------------------------------------------------------------------------------------

/// Makes `fn <module>(m: &Bound<'_, PyModule>) -> PyResult<()>` the body of the extension module `<module>`: the
/// init symbol `pyjvm_ext_init_<module>` (design D5) runs it once and returns the module's table. Option:
/// `#[pyjvm(name = "...")]`.
#[proc_macro_attribute]
pub fn pymodule(attr: TokenStream, item: TokenStream) -> TokenStream {
    let mut func = match syn::parse::<ItemFn>(item.clone()) {
        Ok(f) => f,
        Err(_) => {
            let item2: TokenStream2 = item.into();
            let err = syn::Error::new(
                Span::call_site(),
                "pyjvm 0.1 supports #[pymodule] on a function only: `fn <module>(m: &Bound<'_, PyModule>) -> PyResult<()>`",
            )
            .to_compile_error();
            return quote!(#item2 #err).into();
        }
    };
    match expand_pymodule(attr.into(), &mut func) {
        Ok(out) => out.into(),
        Err(e) => {
            let err = e.to_compile_error();
            func.attrs.retain(|a| !a.path().is_ident("pyjvm") && !a.path().is_ident("pyo3"));
            quote!(#func #err).into()
        }
    }
}

fn expand_pymodule(attr: TokenStream2, func: &mut ItemFn) -> syn::Result<TokenStream2> {
    let mut opts = Options::default();
    if !attr.is_empty() {
        (|input: ParseStream| parse_options(input, &mut opts, false)).parse2(attr)?;
    }
    take_options(&mut func.attrs, &mut opts, false)?;
    check_plain_fn(func, "#[pymodule]")?;
    let shape = "a #[pymodule] function takes one parameter, `m: &Bound<'_, PyModule>` (pyjvm 0.1)";
    if func.sig.inputs.len() != 1 {
        return Err(syn::Error::new_spanned(&func.sig.inputs, shape));
    }
    if let Some(FnArg::Typed(pt)) = func.sig.inputs.first() {
        if !matches!(&*pt.ty, syn::Type::Reference(_)) {
            return Err(syn::Error::new_spanned(&pt.ty, shape));
        }
    }
    let fn_ident = func.sig.ident.clone();
    let name = py_name(&opts, &fn_ident, "module")?;
    let doc = doc_text(&func.attrs)?;
    let span = fn_ident.span();
    let init = format_ident!("pyjvm_ext_init_{}", name, span = span);
    let name_lit = c_bytes(&name, span);
    let doc_tokens = opt_doc(&doc, span);
    Ok(quote! {
        #func

        /// The init symbol of the extension module (design D5); called by the pyJVM runtime and its build tool.
        #[doc(hidden)]
        #[unsafe(no_mangle)]
        pub unsafe extern "C" fn #init(
            api: *const ::pyjvm::__private::PjApi,
        ) -> *const ::pyjvm::__private::PjModuleDef {
            static __PYJVM_MODULE: ::pyjvm::__private::ModuleCell = ::pyjvm::__private::ModuleCell::new();
            // SAFETY: design D5: `api` is null (the build tool) or the runtime's table, valid for the process.
            unsafe {
                ::pyjvm::__private::module_init(
                    api,
                    &__PYJVM_MODULE,
                    ::pyjvm::__private::ModuleInfo {
                        name: #name,
                        name_c: #name_lit,
                        doc: #doc_tokens,
                        version: ::core::concat!(::core::env!("CARGO_PKG_VERSION"), "\0").as_bytes(),
                    },
                    #fn_ident,
                )
            }
        }
    })
}

// ---- wrap_pyfunction!, create_exception! --------------------------------------------------------------------------------

/// `wrap_pyfunction!(f, m)`: the `#[pyfunction]` `f`, for `m.add_function(...)`.
#[proc_macro]
pub fn wrap_pyfunction(input: TokenStream) -> TokenStream {
    let parser = |input: ParseStream| {
        let path: syn::Path = input.parse()?;
        if input.is_empty() {
            return Err(syn::Error::new(
                path.span(),
                "wrap_pyfunction! takes the function and the module: `wrap_pyfunction!(f, m)` (pyjvm 0.1)",
            ));
        }
        input.parse::<Token![,]>()?;
        let module: Expr = input.parse()?;
        if input.peek(Token![,]) {
            input.parse::<Token![,]>()?;
        }
        Ok((path, module))
    };
    match parser.parse(input) {
        Ok((path, module)) => quote!(::pyjvm::__private::wrap_pyfunction(&#path::__PYJVM_DEF, #module)).into(),
        Err(e) => e.to_compile_error().into(),
    }
}

/// `create_exception!(module, Name, Base)` or `create_exception!(module, Name, Base, "doc")`: a module exception
/// type `Name` whose base is the built-in exception type `Base` (`PyValueError`, ...). Add it to its module with
/// `m.add("Name", m.py().get_type::<Name>())`; raise it with `Name::new_err(msg)`.
#[proc_macro]
pub fn create_exception(input: TokenStream) -> TokenStream {
    let parser = |input: ParseStream| {
        let module: Ident = input.parse()?;
        input.parse::<Token![,]>()?;
        let name: Ident = input.parse()?;
        input.parse::<Token![,]>()?;
        let base: syn::Path = input.parse()?;
        let mut doc = None;
        if input.peek(Token![,]) {
            input.parse::<Token![,]>()?;
            if !input.is_empty() {
                doc = Some(input.parse::<LitStr>()?);
                if input.peek(Token![,]) {
                    input.parse::<Token![,]>()?;
                }
            }
        }
        if !input.is_empty() {
            return Err(input.error("create_exception! takes `module, Name, Base` and an optional doc string"));
        }
        Ok((module, name, base, doc))
    };
    let (module, name, base, doc) = match parser.parse(input) {
        Ok(parts) => parts,
        Err(e) => return e.to_compile_error().into(),
    };
    let module_name = module.unraw().to_string();
    let type_name = name.unraw().to_string();
    for (text, id) in [(&module_name, &module), (&type_name, &name)] {
        if !sig::is_py_name(text) {
            return syn::Error::new_spanned(id, format!("`{text}` is not a name pyjvm 0.1 accepts"))
                .to_compile_error()
                .into();
        }
    }
    let doc_value = doc.as_ref().map(|d| d.value());
    if doc_value.as_deref().is_some_and(|d| d.contains('\0')) {
        return syn::Error::new_spanned(doc.as_ref(), "a doc string may not contain a NUL character")
            .to_compile_error()
            .into();
    }
    let doc_attr = doc_value.as_ref().map(|d| quote!(#[doc = #d]));
    let doc_tokens = opt_doc(&doc_value, name.span());
    let name_c = c_bytes(&type_name, name.span());
    quote! {
        #doc_attr
        pub struct #name {
            _private: (),
        }

        impl #name {
            /// This exception with the message `msg`.
            #[allow(dead_code)]
            pub fn new_err(msg: impl ::core::convert::Into<::std::string::String>) -> ::pyjvm::PyErr {
                ::pyjvm::PyErr::new::<#name>(msg)
            }
        }

        impl ::pyjvm::PyTypeInfo for #name {
            fn __pyjvm_type() -> ::pyjvm::__private::ExcType {
                static SLOT: ::pyjvm::__private::ExceptionSlot = ::pyjvm::__private::ExceptionSlot::new(
                    #module_name,
                    #type_name,
                    #name_c,
                    <#base as ::pyjvm::__private::PyBuiltinException>::KIND,
                    #doc_tokens,
                );
                ::pyjvm::__private::ExcType::Module(&SLOT)
            }
        }
    }
    .into()
}

// ---- what pyjvm 0.1 does not have (design D10) --------------------------------------------------------------------------

fn not_in_this_version(item: TokenStream, text: &str) -> TokenStream {
    let item: TokenStream2 = item.into();
    let err = syn::Error::new(Span::call_site(), text).to_compile_error();
    quote!(#err #item).into()
}

/// Not supported in pyjvm 0.1: a compile error.
#[proc_macro_attribute]
pub fn pyclass(_attr: TokenStream, item: TokenStream) -> TokenStream {
    not_in_this_version(
        item,
        "`#[pyclass]` is not supported in pyjvm 0.1: an extension module has functions and exceptions only",
    )
}

/// Not supported in pyjvm 0.1: a compile error.
#[proc_macro_attribute]
pub fn pymethods(_attr: TokenStream, item: TokenStream) -> TokenStream {
    not_in_this_version(
        item,
        "`#[pymethods]` is not supported in pyjvm 0.1: an extension module has functions and exceptions only",
    )
}
