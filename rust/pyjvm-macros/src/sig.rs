// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
//! The type mapping of `#[pyfunction]` (by the written Rust type) and the signature string of design D4.
//!
//! Everything here is plain data over `syn` trees, so the unit tests at the end run without a compiler session.

use quote::ToTokens;
use syn::{Expr, GenericArgument, Lit, PathArguments, ReturnType, Type, UnOp};

/// An integer or float type: the scalars of D4.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Scalar {
    I8,
    I16,
    I32,
    I64,
    Isize,
    U8,
    U16,
    U32,
    U64,
    Usize,
    F32,
    F64,
}

const SCALARS: [(Scalar, &str); 12] = [
    (Scalar::I8, "i8"),
    (Scalar::I16, "i16"),
    (Scalar::I32, "i32"),
    (Scalar::I64, "i64"),
    (Scalar::Isize, "isize"),
    (Scalar::U8, "u8"),
    (Scalar::U16, "u16"),
    (Scalar::U32, "u32"),
    (Scalar::U64, "u64"),
    (Scalar::Usize, "usize"),
    (Scalar::F32, "f32"),
    (Scalar::F64, "f64"),
];

impl Scalar {
    pub fn from_name(name: &str) -> Option<Scalar> {
        SCALARS.iter().find(|(_, n)| *n == name).map(|(s, _)| *s)
    }

    /// The Rust (and D4) name.
    pub fn name(self) -> &'static str {
        SCALARS.iter().find(|(s, _)| *s == self).map(|(_, n)| *n).unwrap_or("?")
    }

    pub fn is_float(self) -> bool {
        matches!(self, Scalar::F32 | Scalar::F64)
    }

    /// The inclusive range of an integer type (`isize`/`usize` are 64-bit, design D6).
    pub fn bounds(self) -> (i128, i128) {
        match self {
            Scalar::I8 => (i8::MIN as i128, i8::MAX as i128),
            Scalar::I16 => (i16::MIN as i128, i16::MAX as i128),
            Scalar::I32 => (i32::MIN as i128, i32::MAX as i128),
            Scalar::I64 | Scalar::Isize => (i64::MIN as i128, i64::MAX as i128),
            Scalar::U8 => (0, u8::MAX as i128),
            Scalar::U16 => (0, u16::MAX as i128),
            Scalar::U32 => (0, u32::MAX as i128),
            Scalar::U64 | Scalar::Usize => (0, u64::MAX as i128),
            Scalar::F32 | Scalar::F64 => (0, 0),
        }
    }
}

/// What a written type is, before `Option`.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Base {
    Scalar(Scalar),
    Bool,
    /// `&str`
    Str,
    /// `String`
    String,
    /// `&[u8]`
    Bytes,
    /// `Vec<u8>`
    ByteVec,
    /// `Vec<T>` of a scalar other than `u8`
    Vec(Scalar),
}

/// A parameter or result type: its base, possibly inside `Option`.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Ty {
    pub base: Base,
    pub opt: bool,
}

impl Ty {
    /// The D4 type text: `i64`, `str`, `bytes`, `vec<f64>`, `opt<str>`, ...
    pub fn sig(&self) -> String {
        let base = match self.base {
            Base::Scalar(s) => s.name().to_string(),
            Base::Bool => "bool".to_string(),
            Base::Str | Base::String => "str".to_string(),
            Base::Bytes | Base::ByteVec => "bytes".to_string(),
            Base::Vec(s) => format!("vec<{}>", s.name()),
        };
        if self.opt {
            format!("opt<{base}>")
        } else {
            base
        }
    }
}

/// A function's result: `None` is `unit`; `raises` when the written type is `PyResult<...>`.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Ret {
    pub ty: Option<Ty>,
    pub raises: bool,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Role {
    Param,
    Return,
}

const PARAM_TYPES: &str = "an integer or float type, `bool`, `&str`, `String`, `&[u8]`, `Vec<u8>`, `Vec<T>` of an integer \
                           or float type, or an `Option` of one of these";
const RETURN_TYPES: &str = "an integer or float type, `bool`, `String`, `Vec<u8>`, `Vec<T>` of an integer or float type, an \
                            `Option` of one of these, `()`, or `PyResult` of one of these";

/// A type as the user wrote it, for messages: `HashMap<String, i64>`, `&[u8]`.
pub fn show_type(ty: &Type) -> String {
    ty.to_token_stream()
        .to_string()
        .replace(" < ", "<")
        .replace("< ", "<")
        .replace(" >", ">")
        .replace(" ,", ",")
        .replace("& ", "&")
        .replace(" [", "[")
        .replace("[ ", "[")
        .replace(" ]", "]")
        .replace(" :: ", "::")
}

fn strip(ty: &Type) -> &Type {
    match ty {
        Type::Group(g) => strip(&g.elem),
        Type::Paren(p) => strip(&p.elem),
        other => other,
    }
}

/// The last path segment of a plain path type (`std::string::String` -> `String`).
fn last_segment(ty: &Type) -> Option<(String, &PathArguments)> {
    match strip(ty) {
        Type::Path(p) if p.qself.is_none() => p.path.segments.last().map(|s| (s.ident.to_string(), &s.arguments)),
        _ => None,
    }
}

fn single_type_arg(args: &PathArguments) -> Option<&Type> {
    match args {
        PathArguments::AngleBracketed(a) if a.args.len() == 1 => match a.args.first() {
            Some(GenericArgument::Type(t)) => Some(t),
            _ => None,
        },
        _ => None,
    }
}

fn is_plain(ty: &Type, name: &str) -> bool {
    matches!(last_segment(ty), Some((n, PathArguments::None)) if n == name)
}

fn is_unit(ty: &Type) -> bool {
    matches!(strip(ty), Type::Tuple(t) if t.elems.is_empty())
}

fn unsupported(ty: &Type, role: Role) -> syn::Error {
    let (what, list) = match role {
        Role::Param => ("parameter", PARAM_TYPES),
        Role::Return => ("return", RETURN_TYPES),
    };
    syn::Error::new_spanned(ty, format!("pyjvm 0.1 does not support the {what} type `{}`: use {list}", show_type(ty)))
}

fn parse_base(ty: &Type, role: Role, in_opt: bool) -> syn::Result<Ty> {
    let plain = Ty { base: Base::Bool, opt: false };
    let with = |base| Ok(Ty { base, ..plain });
    match strip(ty) {
        Type::Reference(r) if role == Role::Param && r.mutability.is_none() => {
            if let Some(lt) = r.lifetime.as_ref().filter(|lt| lt.ident != "_") {
                // the argument lives in the runtime's per-call arena: a named lifetime (`'static` above all) would let
                // the function keep it past the call
                return Err(syn::Error::new_spanned(
                    lt,
                    format!(
                        "pyjvm 0.1 does not support a named lifetime (`{lt}`) on a parameter: the argument is valid only \
                         during the call, so write `&str` or `&[u8]` without a lifetime"
                    ),
                ));
            }
            let elem = strip(&r.elem);
            if is_plain(elem, "str") {
                return with(Base::Str);
            }
            if let Type::Slice(s) = elem {
                if is_plain(&s.elem, "u8") {
                    return with(Base::Bytes);
                }
            }
            Err(unsupported(ty, role))
        }
        t @ Type::Path(_) => {
            let Some((name, args)) = last_segment(t) else { return Err(unsupported(ty, role)) };
            if let PathArguments::None = args {
                if let Some(s) = Scalar::from_name(&name) {
                    return with(Base::Scalar(s));
                }
                return match name.as_str() {
                    "bool" => with(Base::Bool),
                    "String" => with(Base::String),
                    _ => Err(unsupported(ty, role)),
                };
            }
            let Some(inner) = single_type_arg(args) else { return Err(unsupported(ty, role)) };
            match name.as_str() {
                "Vec" => {
                    if is_plain(inner, "u8") {
                        return with(Base::ByteVec);
                    }
                    match last_segment(inner) {
                        Some((n, PathArguments::None)) => match Scalar::from_name(&n) {
                            Some(s) => with(Base::Vec(s)),
                            None => Err(unsupported(ty, role)),
                        },
                        _ => Err(unsupported(ty, role)),
                    }
                }
                "Option" => {
                    if in_opt {
                        return Err(syn::Error::new_spanned(
                            ty,
                            format!("pyjvm 0.1 does not support `{}`: an `Option` inside an `Option`", show_type(ty)),
                        ));
                    }
                    let inner = parse_base(inner, role, true).map_err(|e| {
                        if e.to_string().contains("named lifetime") { e } else { unsupported(ty, role) }
                    })?;
                    Ok(Ty { base: inner.base, opt: true })
                }
                _ => Err(unsupported(ty, role)),
            }
        }
        _ => Err(unsupported(ty, role)),
    }
}

/// The D4 type of a parameter, from its written Rust type.
pub fn param_type(ty: &Type) -> syn::Result<Ty> {
    parse_base(ty, Role::Param, false)
}

/// The D4 result of a function, from its written return type.
pub fn return_type(rt: &ReturnType) -> syn::Result<Ret> {
    let ty = match rt {
        ReturnType::Default => return Ok(Ret { ty: None, raises: false }),
        ReturnType::Type(_, ty) => &**ty,
    };
    if is_unit(ty) {
        return Ok(Ret { ty: None, raises: false });
    }
    if let Some((name, args)) = last_segment(ty) {
        if name == "PyResult" {
            let Some(inner) = single_type_arg(args) else {
                return Err(syn::Error::new_spanned(ty, "`PyResult` takes one type: `PyResult<T>` (pyjvm 0.1)"));
            };
            if is_unit(inner) {
                return Ok(Ret { ty: None, raises: true });
            }
            return Ok(Ret { ty: Some(parse_base(inner, Role::Return, false)?), raises: true });
        }
    }
    Ok(Ret { ty: Some(parse_base(ty, Role::Return, false)?), raises: false })
}

// ---- defaults ------------------------------------------------------------------------------------------------------

/// A default value of D4, as written in `#[pyjvm(signature = (...))]`.
#[derive(Clone, PartialEq, Debug)]
pub enum DefaultValue {
    None,
    Bool(bool),
    Int(i128),
    Float(f64),
    Str(String),
}

fn not_literal(e: &Expr, pname: &str) -> syn::Error {
    syn::Error::new_spanned(
        e,
        format!(
            "the default of `{pname}` must be a literal (an integer, a float, a string, `true`, `false` or `None`) \
             in pyjvm 0.1"
        ),
    )
}

fn lit_value(lit: &Lit, negative: bool, e: &Expr, pname: &str) -> syn::Result<DefaultValue> {
    match lit {
        Lit::Int(i) => {
            let v: i128 = i
                .base10_parse()
                .map_err(|_| syn::Error::new_spanned(e, format!("the default of `{pname}` is too large")))?;
            Ok(DefaultValue::Int(if negative { -v } else { v }))
        }
        Lit::Float(f) => {
            let v: f64 = f.base10_parse().map_err(|_| not_literal(e, pname))?;
            Ok(DefaultValue::Float(if negative { -v } else { v }))
        }
        Lit::Str(s) if !negative => Ok(DefaultValue::Str(s.value())),
        Lit::Bool(b) if !negative => Ok(DefaultValue::Bool(b.value)),
        _ => Err(not_literal(e, pname)),
    }
}

/// The literal a default expression is; anything else (a constant, a call, an operation) is an error.
pub fn default_value(e: &Expr, pname: &str) -> syn::Result<DefaultValue> {
    match e {
        Expr::Group(g) => default_value(&g.expr, pname),
        Expr::Lit(l) => lit_value(&l.lit, false, e, pname),
        Expr::Unary(u) if matches!(u.op, UnOp::Neg(_)) => match &*u.expr {
            Expr::Lit(l) if matches!(l.lit, Lit::Int(_) | Lit::Float(_)) => lit_value(&l.lit, true, e, pname),
            _ => Err(not_literal(e, pname)),
        },
        Expr::Path(p) if p.qself.is_none() && p.attrs.is_empty() && p.path.is_ident("None") => Ok(DefaultValue::None),
        _ => Err(not_literal(e, pname)),
    }
}

/// The D4 text of a default for a parameter of type `ty`, or why it does not fit (message only).
pub fn default_text(d: &DefaultValue, ty: &Ty, pname: &str) -> Result<String, String> {
    let misfit = || format!("the default of `{pname}` does not fit its type `{}`", ty.sig());
    match d {
        DefaultValue::None if ty.opt => Ok("None".to_string()),
        DefaultValue::None => Err(format!("the default `None` of `{pname}` needs an `Option` parameter")),
        DefaultValue::Bool(b) if ty.base == Base::Bool => Ok(if *b { "True" } else { "False" }.to_string()),
        DefaultValue::Int(v) => match ty.base {
            Base::Scalar(s) if s.is_float() => float_repr(*v as f64).ok_or_else(misfit),
            Base::Scalar(s) => {
                let (lo, hi) = s.bounds();
                if *v < lo || *v > hi {
                    Err(format!("the default {v} of `{pname}` is outside the range of {}", s.name()))
                } else {
                    Ok(v.to_string())
                }
            }
            _ => Err(misfit()),
        },
        DefaultValue::Float(f) => match ty.base {
            Base::Scalar(s) if s.is_float() => {
                float_repr(*f).ok_or_else(|| format!("the default of `{pname}` is outside the range of a double"))
            }
            _ => Err(misfit()),
        },
        DefaultValue::Str(s) if matches!(ty.base, Base::Str | Base::String) => Ok(json_string(s)),
        _ => Err(misfit()),
    }
}

/// Python's `repr` of a finite float (`1.5`, `0.0001`, `1e+16`, `-2.5e-05`); None for an infinity or NaN.
pub fn float_repr(v: f64) -> Option<String> {
    if !v.is_finite() {
        return None;
    }
    if v == 0.0 {
        return Some(if v.is_sign_negative() { "-0.0" } else { "0.0" }.to_string());
    }
    // `{:e}` gives the shortest digits that round-trip, as Python's repr does: d.ddd e exp
    let text = format!("{v:e}");
    let (mantissa, exp) = text.split_once('e')?;
    let exp: i32 = exp.parse().ok()?;
    let negative = mantissa.starts_with('-');
    let digits: String = mantissa.chars().filter(|c| c.is_ascii_digit()).collect();
    let sign = if negative { "-" } else { "" };
    if (-4..16).contains(&exp) {
        let body = if exp >= 0 {
            let point = exp as usize + 1;
            if digits.len() <= point {
                format!("{digits}{}.0", "0".repeat(point - digits.len()))
            } else {
                format!("{}.{}", &digits[..point], &digits[point..])
            }
        } else {
            format!("0.{}{digits}", "0".repeat((-exp - 1) as usize))
        };
        Some(format!("{sign}{body}"))
    } else {
        let rest = if digits.len() > 1 { format!(".{}", &digits[1..]) } else { String::new() };
        let esign = if exp < 0 { '-' } else { '+' };
        Some(format!("{sign}{}{rest}e{esign}{:02}", &digits[..1], exp.abs()))
    }
}

/// A JSON string of printable ASCII, every other character as a `\u` escape (D4's string default).
pub fn json_string(s: &str) -> String {
    let mut out = String::from("\"");
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            ' '..='~' => out.push(c),
            _ => {
                let mut units = [0u16; 2];
                for u in c.encode_utf16(&mut units) {
                    out.push_str(&format!("\\u{u:04x}"));
                }
            }
        }
    }
    out.push('"');
    out
}

// ---- the signature string ------------------------------------------------------------------------------------------

/// One parameter: its Python name, its type and the D4 text of its default.
#[derive(Clone, PartialEq, Debug)]
pub struct Param {
    pub name: String,
    pub ty: Ty,
    pub default: Option<String>,
}

/// One item of a signature, in order.
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Item {
    Slash,
    Star,
    /// The index into the parameter list.
    Param(usize),
}

/// The D4 signature string: `(a:i64,b:i64)->i64`, `(xs:vec<f64>,*,strict:bool=False)->f64!`.
pub fn signature_string(items: &[Item], params: &[Param], ret: &Ret) -> String {
    let parts: Vec<String> = items
        .iter()
        .map(|item| match item {
            Item::Slash => "/".to_string(),
            Item::Star => "*".to_string(),
            Item::Param(i) => {
                let p = &params[*i];
                match &p.default {
                    Some(d) => format!("{}:{}={d}", p.name, p.ty.sig()),
                    None => format!("{}:{}", p.name, p.ty.sig()),
                }
            }
        })
        .collect();
    let ret_text = ret.ty.map(|t| t.sig()).unwrap_or_else(|| "unit".to_string());
    format!("({})->{ret_text}{}", parts.join(","), if ret.raises { "!" } else { "" })
}

/// Python's rules for a parameter list (the runtime's `ExtSignature.parse` refuses the same): `/` once, not first
/// and not after `*`; `*` once and followed by a parameter; no parameter without a default after one with a default
/// before `*`. The message names the rule.
pub fn check_order(items: &[Item], params: &[Param]) -> Result<(), String> {
    let (mut slash, mut star, mut default_seen, mut any) = (false, false, false, false);
    for (k, item) in items.iter().enumerate() {
        match item {
            Item::Slash => {
                if slash {
                    return Err("`/` may appear only once".into());
                }
                if star {
                    return Err("`/` may not follow `*`".into());
                }
                if !any {
                    return Err("`/` needs a parameter before it".into());
                }
                slash = true;
            }
            Item::Star => {
                if star {
                    return Err("`*` may appear only once".into());
                }
                if !matches!(items.get(k + 1), Some(Item::Param(_))) {
                    return Err("`*` must be followed by a keyword-only parameter".into());
                }
                star = true;
            }
            Item::Param(i) => {
                any = true;
                let p = &params[*i];
                if !star {
                    if p.default.is_some() {
                        default_seen = true;
                    } else if default_seen {
                        return Err(format!("parameter `{}` without a default follows a parameter with a default", p.name));
                    }
                }
            }
        }
    }
    Ok(())
}

/// A Python identifier of D2/D4: ASCII letters, digits and `_`, not starting with a digit.
pub fn is_py_name(s: &str) -> bool {
    let mut chars = s.chars();
    matches!(chars.next(), Some(c) if c.is_ascii_alphabetic() || c == '_')
        && chars.all(|c| c.is_ascii_alphanumeric() || c == '_')
}

#[cfg(test)]
mod tests {
    use super::*;
    use syn::parse_quote;

    fn sig_of(params: &[(&str, Type)], ret: ReturnType) -> String {
        let ps: Vec<Param> =
            params.iter().map(|(n, t)| Param { name: n.to_string(), ty: param_type(t).unwrap(), default: None }).collect();
        let items: Vec<Item> = (0..ps.len()).map(Item::Param).collect();
        signature_string(&items, &ps, &return_type(&ret).unwrap())
    }

    #[test]
    fn the_three_examples_of_d4() {
        assert_eq!(sig_of(&[("a", parse_quote!(i64)), ("b", parse_quote!(i64))], parse_quote!(-> i64)), "(a:i64,b:i64)->i64");
        assert_eq!(sig_of(&[("data", parse_quote!(&[u8]))], parse_quote!(-> u32)), "(data:bytes)->u32");
        let xs = Param { name: "xs".into(), ty: param_type(&parse_quote!(Vec<f64>)).unwrap(), default: None };
        let strict_ty = param_type(&parse_quote!(bool)).unwrap();
        let d = default_text(&default_value(&parse_quote!(false), "strict").unwrap(), &strict_ty, "strict").unwrap();
        let strict = Param { name: "strict".into(), ty: strict_ty, default: Some(d) };
        let ret = return_type(&parse_quote!(-> PyResult<f64>)).unwrap();
        assert_eq!(
            signature_string(&[Item::Param(0), Item::Star, Item::Param(1)], &[xs, strict], &ret),
            "(xs:vec<f64>,*,strict:bool=False)->f64!"
        );
    }

    #[test]
    fn written_types() {
        let t = |ty: Type| param_type(&ty).map(|t| t.sig()).unwrap();
        assert_eq!(t(parse_quote!(&str)), "str");
        assert_eq!(t(parse_quote!(&'_ str)), "str");
        for named in [parse_quote!(&'a str), parse_quote!(&'static [u8]), parse_quote!(Option<&'static str>)] {
            let ty: Type = named;
            let err = param_type(&ty).unwrap_err().to_string();
            assert!(err.starts_with("pyjvm 0.1 does not support a named lifetime"), "{err}");
        }
        assert_eq!(t(parse_quote!(String)), "str");
        assert_eq!(t(parse_quote!(std::string::String)), "str");
        assert_eq!(t(parse_quote!(Vec<u8>)), "bytes");
        assert_eq!(t(parse_quote!(Vec<u16>)), "vec<u16>");
        assert_eq!(t(parse_quote!(Option<&[u8]>)), "opt<bytes>");
        assert_eq!(t(parse_quote!(Option<Vec<f32>>)), "opt<vec<f32>>");
        assert_eq!(t(parse_quote!(usize)), "usize");
        for bad in [
            parse_quote!(HashMap<String, i64>),
            parse_quote!(Vec<bool>),
            parse_quote!(Vec<String>),
            parse_quote!(&mut [u8]),
            parse_quote!(&[i64]),
            parse_quote!(Option<Option<i64>>),
            parse_quote!(char),
            parse_quote!(i128),
            parse_quote!((i64, i64)),
        ] {
            let ty: Type = bad;
            assert!(param_type(&ty).is_err(), "{}", show_type(&ty));
        }
        let err = param_type(&parse_quote!(HashMap<String, i64>)).unwrap_err().to_string();
        assert!(err.starts_with("pyjvm 0.1 does not support the parameter type `HashMap<String, i64>`"), "{err}");
        let r = |rt: ReturnType| return_type(&rt).map(|r| (r.ty.map(|t| t.sig()), r.raises));
        assert_eq!(r(parse_quote!()).unwrap(), (None, false));
        assert_eq!(r(parse_quote!(-> ())).unwrap(), (None, false));
        assert_eq!(r(parse_quote!(-> PyResult<()>)).unwrap(), (None, true));
        assert_eq!(r(parse_quote!(-> Option<String>)).unwrap(), (Some("opt<str>".into()), false));
        assert_eq!(r(parse_quote!(-> PyResult<Vec<u8>>)).unwrap(), (Some("bytes".into()), true));
        assert!(r(parse_quote!(-> &'static str)).is_err());
        assert!(r(parse_quote!(-> Result<i64, PyErr>)).is_err());
    }

    #[test]
    fn defaults() {
        let ty = |t: Type| param_type(&t).unwrap();
        let d = |e: Expr, t: Type| default_text(&default_value(&e, "x").unwrap(), &ty(t), "x");
        assert_eq!(d(parse_quote!(true), parse_quote!(bool)).unwrap(), "True");
        assert_eq!(d(parse_quote!(-5), parse_quote!(i8)).unwrap(), "-5");
        assert!(d(parse_quote!(128), parse_quote!(i8)).unwrap_err().contains("outside the range of i8"));
        assert!(d(parse_quote!(-1), parse_quote!(u8)).is_err());
        assert_eq!(d(parse_quote!(2), parse_quote!(f64)).unwrap(), "2.0");
        assert_eq!(d(parse_quote!(1.5), parse_quote!(f32)).unwrap(), "1.5");
        assert!(d(parse_quote!(1.5), parse_quote!(i64)).is_err());
        assert_eq!(d(parse_quote!(None), parse_quote!(Option<i64>)).unwrap(), "None");
        assert_eq!(d(parse_quote!(3), parse_quote!(Option<i64>)).unwrap(), "3");
        assert!(d(parse_quote!(None), parse_quote!(i64)).is_err());
        assert_eq!(d(parse_quote!("a\"\u{e9}\u{1F600}"), parse_quote!(&str)).unwrap(), "\"a\\\"\\u00e9\\ud83d\\ude00\"");
        assert!(d(parse_quote!("s"), parse_quote!(&[u8])).is_err());
        for bad in [parse_quote!(LIMIT), parse_quote!(1 + 2), parse_quote!(f()), parse_quote!(b"x"), parse_quote!(Some(1))] {
            let e: Expr = bad;
            let err = default_value(&e, "x").unwrap_err().to_string();
            assert!(err.starts_with("the default of `x` must be a literal"), "{err}");
        }
    }

    #[test]
    fn float_repr_is_pythons() {
        for (v, s) in [
            (1.5, "1.5"),
            (2.0, "2.0"),
            (0.1, "0.1"),
            (0.0001, "0.0001"),
            (0.00001, "1e-05"),
            (-2.5e-5, "-2.5e-05"),
            (1e15, "1000000000000000.0"),
            (1e16, "1e+16"),
            (1.25e17, "1.25e+17"),
            (1234567890123456.7, "1234567890123456.8"),
            (123456.789, "123456.789"),
            (-0.0, "-0.0"),
            (1e300, "1e+300"),
            (5e-324, "5e-324"),
        ] {
            assert_eq!(float_repr(v).unwrap(), s, "{v:e}");
        }
        assert_eq!(float_repr(f64::INFINITY), None);
    }

    #[test]
    fn order_rules() {
        let p = |n: &str, d: bool| Param {
            name: n.into(),
            ty: Ty { base: Base::Scalar(Scalar::I64), opt: false },
            default: d.then(|| "1".to_string()),
        };
        let ps = [p("a", false), p("b", true), p("c", false)];
        let (s, k, q) = (Item::Slash, Item::Star, Item::Param);
        assert!(check_order(&[q(0), s, q(1), k, q(2)], &ps).is_ok());
        assert!(check_order(&[q(0), q(1), q(2)], &ps).unwrap_err().contains("without a default"));
        assert!(check_order(&[s, q(0)], &ps).is_err());
        assert!(check_order(&[q(0), k], &ps).is_err());
        assert!(check_order(&[q(0), k, q(1), s], &ps).is_err());
        assert!(check_order(&[q(0), k, k, q(1)], &ps).is_err());
    }
}
