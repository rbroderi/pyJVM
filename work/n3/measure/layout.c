// N3 measurement: struct layouts and a few constants for the socket layer (Linux x86-64 glibc). No sockets are created.
#define _GNU_SOURCE
#include <stdio.h>
#include <stddef.h>
#include <sys/types.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/uio.h>
#include <sys/time.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <netdb.h>
#include <net/if.h>
#include <poll.h>
#include <errno.h>
#define S(t) printf("SIZE %s %zu\n", #t, sizeof(t))
#define O(t, f) printf("  OFF %s.%s %zu size %zu\n", #t, #f, offsetof(t, f), sizeof(((t*)0)->f))
#define C(n) printf("CONST %s %ld\n", #n, (long)(n))
int main(void) {
    S(struct sockaddr); O(struct sockaddr, sa_family); O(struct sockaddr, sa_data);
    S(struct sockaddr_in); O(struct sockaddr_in, sin_family); O(struct sockaddr_in, sin_port); O(struct sockaddr_in, sin_addr);
    S(struct sockaddr_in6); O(struct sockaddr_in6, sin6_family); O(struct sockaddr_in6, sin6_port); O(struct sockaddr_in6, sin6_flowinfo); O(struct sockaddr_in6, sin6_addr); O(struct sockaddr_in6, sin6_scope_id);
    S(struct sockaddr_un); O(struct sockaddr_un, sun_family); O(struct sockaddr_un, sun_path);
    S(struct sockaddr_storage);
    S(struct addrinfo); O(struct addrinfo, ai_flags); O(struct addrinfo, ai_family); O(struct addrinfo, ai_socktype); O(struct addrinfo, ai_protocol); O(struct addrinfo, ai_addrlen); O(struct addrinfo, ai_addr); O(struct addrinfo, ai_canonname); O(struct addrinfo, ai_next);
    S(struct msghdr); O(struct msghdr, msg_name); O(struct msghdr, msg_namelen); O(struct msghdr, msg_iov); O(struct msghdr, msg_iovlen); O(struct msghdr, msg_control); O(struct msghdr, msg_controllen); O(struct msghdr, msg_flags);
    S(struct iovec); O(struct iovec, iov_base); O(struct iovec, iov_len);
    S(struct cmsghdr); O(struct cmsghdr, cmsg_len); O(struct cmsghdr, cmsg_level); O(struct cmsghdr, cmsg_type);
    printf("CMSG_LEN(0) %zu CMSG_LEN(4) %zu CMSG_SPACE(4) %zu CMSG_SPACE(1) %zu CMSG_SPACE(8) %zu CMSG_SPACE(12) %zu\n", CMSG_LEN(0), CMSG_LEN(4), CMSG_SPACE(4), CMSG_SPACE(1), CMSG_SPACE(8), CMSG_SPACE(12));
    S(struct linger); O(struct linger, l_onoff); O(struct linger, l_linger);
    S(struct timeval); O(struct timeval, tv_sec); O(struct timeval, tv_usec);
    S(struct ucred); O(struct ucred, pid); O(struct ucred, uid); O(struct ucred, gid);
    S(struct ip_mreq); S(struct ip_mreqn); S(struct ipv6_mreq);
    S(struct if_nameindex); O(struct if_nameindex, if_index); O(struct if_nameindex, if_name);
    S(struct hostent); O(struct hostent, h_name); O(struct hostent, h_aliases); O(struct hostent, h_addrtype); O(struct hostent, h_length); O(struct hostent, h_addr_list); S(struct servent); O(struct servent, s_name); O(struct servent, s_port); O(struct servent, s_proto);
    S(struct protoent); O(struct protoent, p_proto);
    S(struct pollfd); S(socklen_t); S(sa_family_t); S(in_port_t);
    C(AF_UNSPEC); C(AF_UNIX); C(AF_INET); C(AF_INET6); C(SOCK_STREAM); C(SOCK_DGRAM); C(SOCK_RAW); C(SOCK_SEQPACKET); C(SOCK_NONBLOCK); C(SOCK_CLOEXEC);
    C(SOL_SOCKET); C(SO_REUSEADDR); C(SO_TYPE); C(SO_ERROR); C(SO_DOMAIN); C(SO_PROTOCOL); C(SO_ACCEPTCONN); C(SO_PEERCRED); C(SO_PASSCRED); C(SO_RCVBUF); C(SO_SNDBUF); C(SO_LINGER); C(SO_KEEPALIVE); C(SO_REUSEPORT); C(SO_BROADCAST); C(SO_RCVTIMEO); C(SO_SNDTIMEO);
    C(SCM_RIGHTS); C(SCM_CREDENTIALS); C(MSG_NOSIGNAL); C(MSG_DONTWAIT); C(MSG_PEEK); C(MSG_TRUNC); C(MSG_CTRUNC); C(MSG_CMSG_CLOEXEC); C(MSG_WAITALL); C(MSG_OOB);
    C(IPPROTO_TCP); C(IPPROTO_UDP); C(IPPROTO_IPV6); C(TCP_NODELAY); C(IPV6_V6ONLY); C(SOMAXCONN); C(SHUT_RD); C(SHUT_WR); C(SHUT_RDWR);
    C(AI_PASSIVE); C(AI_CANONNAME); C(AI_NUMERICHOST); C(AI_NUMERICSERV); C(AI_ADDRCONFIG); C(AI_V4MAPPED); C(AI_ALL);
    C(NI_NUMERICHOST); C(NI_NUMERICSERV); C(NI_NAMEREQD); C(NI_DGRAM); C(NI_NOFQDN); C(NI_MAXHOST); C(NI_MAXSERV);
    C(EAI_BADFLAGS); C(EAI_NONAME); C(EAI_AGAIN); C(EAI_FAIL); C(EAI_FAMILY); C(EAI_SOCKTYPE); C(EAI_SERVICE); C(EAI_MEMORY); C(EAI_SYSTEM); C(EAI_OVERFLOW); C(EAI_NODATA); C(EAI_ADDRFAMILY);
    C(EINTR); C(EAGAIN); C(EINPROGRESS); C(EALREADY); C(EISCONN); C(ENOTCONN); C(ECONNREFUSED); C(ECONNRESET); C(EPIPE); C(EADDRINUSE); C(EADDRNOTAVAIL); C(EAFNOSUPPORT); C(EPROTONOSUPPORT); C(ENOTSOCK); C(EDESTADDRREQ); C(EMSGSIZE); C(EOPNOTSUPP); C(ETIMEDOUT); C(ENOBUFS); C(EBADF); C(EINVAL); C(ENOENT); C(EACCES); C(ECONNABORTED); C(EPROTOTYPE); C(ENOPROTOOPT); C(ESOCKTNOSUPPORT);
    C(POLLIN); C(POLLOUT); C(POLLERR); C(POLLHUP); C(POLLNVAL); C(POLLPRI); C(IF_NAMESIZE); C(INET_ADDRSTRLEN); C(INET6_ADDRSTRLEN);
    for (int e = -1; e >= -12; e--) printf("GAI %d %s\n", e, gai_strerror(e));
    printf("GAI -101 %s\n", gai_strerror(-101));
    return 0;
}
