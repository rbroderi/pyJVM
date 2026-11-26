#!/bin/bash
# Static greps of the corpus for tests that could leave loopback (nothing is executed).
cd ~/cpython/Lib/test
echo "--- external names / network resource in test_socket.py"
grep -n "python\.org\|example\.\|pythontest\|requires('network')\|requires_resource('network')\|sethostname(\|def test_host_resolution\|def testHostnameRes\|1\.2\.3\.400\|def test_idna\|def testGetServBy\|gethostbyname(\|gethostbyaddr(\|getfqdn(\|'0\.1\.1\.~1'\|def test_getaddrinfo\|def test_getnameinfo\|socket_helper.transient" test_socket.py | cut -c1-170 | head -70
echo "--- same in test_socketserver test_httpservers test_selectors test_timeout"
grep -n "python\.org\|example\.\|pythontest\|requires('network')\|requires_resource('network')\|transient_internet\|getfqdn" test_socketserver.py test_httpservers.py test_selectors.py test_timeout.py | cut -c1-170 | head -30
echo "--- asyncio"
grep -ln "python\.org\|example\.com\|pythontest\|requires('network')\|transient_internet" test_asyncio/*.py
grep -n "python\.org\|example\.com\|pythontest" test_asyncio/test_events.py test_asyncio/test_base_events.py test_asyncio/test_streams.py test_asyncio/test_selector_events.py test_asyncio/test_sock_lowlevel.py test_asyncio/test_server.py | cut -c1-170 | head -30
echo "--- HOST values"; grep -n "^HOST\|^HOSTv" support/socket_helper.py
echo "--- alarm / kill users in test_socket"; grep -n "signal\.alarm\|setitimer\|os\.kill\|pthread_kill" test_socket.py test_selectors.py test_asyncio/test_unix_events.py test_asyncio/test_events.py | cut -c1-140 | head -30
echo "--- fd exhaustion / rlimit"; grep -n "RLIMIT\|setrlimit\|EMFILE" test_socket.py test_selectors.py test_socketserver.py test_httpservers.py test_asyncio/*.py | cut -c1-140 | head
