// SPDX-License-Identifier: GPL-3.0-or-later
// Test-only stand-in for CPython's Python.h, used by tools/build_ctypes_test.py to compile CPython's
// Modules/_ctypes/_ctypes_test.c unmodified into a plain shared library.
//
// That file names a few Python C-API types and functions, for the module object only (the methods
// get_last_tf_arg_s, get_last_tf_arg_u, func_si, func, get_generated_test_data and the module definition) and for
// _testfunc_pylist_append. ctypes loads the library as a plain C library and never makes a Python module of it, so
// none of these functions may ever run: each body here is abort(). Declaring them keeps the unmodified file
// compiling and linking without an interpreter.
#ifndef PYJVM_CTYPES_TEST_STUB_PYTHON_H
#define PYJVM_CTYPES_TEST_STUB_PYTHON_H

// What CPython's Python.h includes and _ctypes_test.c relies on without including it itself (va_start, sqrt, ...).
#include <limits.h>
#include <math.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "pyconfig.h"

#ifdef _WIN32
#  define Py_EXPORTED_SYMBOL __declspec(dllexport)
#  define _Py_thread_local __declspec(thread)
#else
#  define Py_EXPORTED_SYMBOL __attribute__((visibility("default")))
#  define _Py_thread_local _Thread_local
#endif

typedef ptrdiff_t Py_ssize_t;
typedef struct _pyjvm_stub_object PyObject;

typedef PyObject *(*PyCFunction)(PyObject *, PyObject *);

typedef struct PyMethodDef {
    const char *ml_name;
    PyCFunction ml_meth;
    int ml_flags;
    const char *ml_doc;
} PyMethodDef;

#define METH_VARARGS 0x0001
#define METH_NOARGS 0x0004
#define METH_O 0x0008

typedef struct PyModuleDef_Slot {
    int slot;
    void *value;
} PyModuleDef_Slot;

#define Py_mod_multiple_interpreters 3
#define Py_mod_gil 4
#define Py_MOD_PER_INTERPRETER_GIL_SUPPORTED ((void *)2)
#define Py_MOD_GIL_NOT_USED ((void *)1)

typedef struct PyModuleDef_Base {
    void *ob_base[2];
    PyObject *(*m_init)(void);
    Py_ssize_t m_index;
    PyObject *m_copy;
} PyModuleDef_Base;

#define PyModuleDef_HEAD_INIT {{0, 0}, 0, 0, 0}

typedef struct PyModuleDef {
    PyModuleDef_Base m_base;
    const char *m_name;
    const char *m_doc;
    Py_ssize_t m_size;
    PyMethodDef *m_methods;
    PyModuleDef_Slot *m_slots;
    void *m_traverse;
    void *m_clear;
    void *m_free;
} PyModuleDef;

#define PyMODINIT_FUNC Py_EXPORTED_SYMBOL PyObject *

// The six functions the module object and the list helper call, plus the helpers of the generated test data.
// Every body is abort(): none of them is reachable from a library that is only dlopen()ed.
static PyObject *PyModuleDef_Init(PyModuleDef *def) { (void)def; abort(); }
static int PyArg_ParseTuple(PyObject *args, const char *format, ...) { (void)args; (void)format; abort(); }
static int PyList_Append(PyObject *list, PyObject *item) { (void)list; (void)item; abort(); }
static PyObject *PyLong_FromLongLong(long long v) { (void)v; abort(); }
static PyObject *PyLong_FromUnsignedLongLong(unsigned long long v) { (void)v; abort(); }
static PyObject *pyjvm_stub_none(void) { abort(); }

static PyObject *PyList_New(Py_ssize_t size) { (void)size; abort(); }
static PyObject *PyLong_FromLong(long v) { (void)v; abort(); }
static PyObject *PyBytes_FromStringAndSize(const char *s, Py_ssize_t n) { (void)s; (void)n; abort(); }
static PyObject *PyUnicode_FromString(const char *s) { (void)s; abort(); }
static int PyUnicode_CompareWithASCIIString(PyObject *o, const char *s) { (void)o; (void)s; abort(); }
static int pyjvm_stub_unicode_check(PyObject *o) { (void)o; abort(); }
static void PyErr_SetString(PyObject *exc, const char *text) { (void)exc; (void)text; abort(); }
static PyObject *PyErr_Format(PyObject *exc, const char *format, ...) { (void)exc; (void)format; abort(); }
static PyObject *pyjvm_stub_exception(void) { abort(); }
static void Py_DECREF(PyObject *o) { (void)o; abort(); }
static PyObject *Py_NewRef(PyObject *o) { (void)o; abort(); }

#define Py_None (pyjvm_stub_none())
#define Py_RETURN_NONE return Py_NewRef(Py_None)
#define PyUnicode_Check(o) pyjvm_stub_unicode_check(o)
#define PyExc_TypeError (pyjvm_stub_exception())
#define PyExc_ValueError (pyjvm_stub_exception())

#endif
