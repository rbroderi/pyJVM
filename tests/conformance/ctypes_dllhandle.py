import os
import sys

print(os.name)
if os.name == "nt":
    import nt
    print(type(sys.dllhandle).__name__)
    print(sys.dllhandle != 0)
    print(hex(nt._LOAD_LIBRARY_SEARCH_DEFAULT_DIRS), hex(nt._LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR))
else:
    print(hasattr(sys, "dllhandle"))
    print(hasattr(os, "_LOAD_LIBRARY_SEARCH_DEFAULT_DIRS"), hasattr(os, "_LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR"))
