#!/bin/bash
# Struct layouts (C) and libc symbols. No JVM.
cd /mnt/e/pyjvm-work/n3
gcc -O0 -o /tmp/n3layout layout.c && /tmp/n3layout > layout.txt; echo "layout rc=$?"; wc -l layout.txt
libc=$(ldconfig -p | awk '/libc.so.6 .*x86-64/ {print $NF; exit}')
echo "LIBC $libc $(ldd --version | head -1)" > symbols.txt
uname -r >> symbols.txt
for f in socket socketpair bind listen accept accept4 connect send sendto recv recvfrom sendmsg recvmsg shutdown getsockname getpeername getsockopt setsockopt getaddrinfo freeaddrinfo gai_strerror getnameinfo gethostname sethostname gethostbyname_r gethostbyaddr_r getservbyname_r getservbyport_r getprotobyname_r if_nameindex if_freenameindex if_nametoindex if_indextoname inet_pton inet_ntop inet_aton sendfile close poll; do
  nm -D --with-symbol-versions "$libc" | awk -v f="$f" '{split($3,a,"@"); if (a[1]==f) print "SYM", $2, $3}' >> symbols.txt
done
cat symbols.txt | head -80
echo "--- sysctl"; cat /proc/sys/net/core/somaxconn /proc/sys/net/ipv4/ip_local_port_range /proc/sys/net/ipv6/conf/all/disable_ipv6 /proc/sys/net/core/rmem_default /proc/sys/net/core/wmem_default /proc/sys/net/unix/max_dgram_qlen 2>&1
echo "--- interfaces"; ls /sys/class/net; cat /etc/hosts | grep -v "^#" | head; grep hosts /etc/nsswitch.conf; getent ahosts localhost
