// SPDX-License-Identifier: GPL-3.0-or-later
// Test-only stand-in for CPython's pyconfig.h, used by tools/build_ctypes_test.py to compile CPython's
// Modules/_ctypes/_ctypes_test.c unmodified into a plain shared library (no Python.h, no interpreter).
// It defines only what that file reads (checked against every #if of the file): the wchar and complex feature macros and the
// Windows platform macros CPython's PC/pyconfig.h defines.
#ifndef PYJVM_CTYPES_TEST_STUB_PYCONFIG_H
#define PYJVM_CTYPES_TEST_STUB_PYCONFIG_H

// HAVE_WCHAR_H: PC/pyconfig.h and configure both define it; without it _ctypes_test.c leaves out my_wcsdup and my_wcslen.
#define HAVE_WCHAR_H 1
// _Py_FFI_SUPPORT_C_COMPLEX: configure defines it on Linux (C11 complex through libffi); PC/pyconfig.h does not on Windows.
#if defined(__linux__) && defined(__GNUC__)
#  define _Py_FFI_SUPPORT_C_COMPLEX 1
#endif

#ifdef _WIN32
#  define MS_WINDOWS
#  define MS_WIN32
#  ifdef _WIN64
#    define MS_WIN64
#  endif
#endif

#endif
