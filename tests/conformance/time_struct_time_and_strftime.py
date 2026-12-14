# time.struct_time, gmtime, asctime, strftime and strptime (calendar conversion).
import time

t = time.gmtime(0)
print(t)
print(tuple(t), t.tm_year, t.tm_zone, t.tm_gmtoff, len(t), t[0], t[-1])
u = time.gmtime(1700000000)
print(u, time.asctime(u))
print(time.strftime("%Y-%m-%d %H:%M:%S %a %A %b %B %j %U %W %w %p %y %I %e %% %c %x %X", u))
print(time.struct_time((2020, 1, 2, 3, 4, 5, 3, 2, 0)))
print(time.struct_time((2020, 1, 2, 3, 4, 5, 3, 2, 0)) == (2020, 1, 2, 3, 4, 5, 3, 2, 0))
print(time.mktime(time.localtime(1700000000)) == 1700000000.0)
print(time.strptime("2020-02-03 04:05:06", "%Y-%m-%d %H:%M:%S"))
print(time.gmtime(-1).tm_year, time.gmtime(86400 * 365.25 * 100).tm_year)
try:
    time.struct_time((1, 2, 3))
except TypeError as exc:
    print("TypeError")

# C25: the zone of a gmtime struct (GMT where the C library fills tm_zone, UTC otherwise) and the other zone paths.
import sys
g = time.gmtime(0)
print("gmtime tm_zone ->", repr(g.tm_zone))
print("gmtime tm_gmtoff ->", repr(g.tm_gmtoff), "tm_isdst ->", repr(g.tm_isdst))
if sys.platform != "win32":   # Windows' strftime prints the host's local zone for these
    print("strftime %Z ->", repr(time.strftime("%Z", g)))
    print("strftime %z ->", repr(time.strftime("%z", g)))
print("now gmtime tm_zone ->", repr(time.gmtime().tm_zone))
nine = time.struct_time((2020, 1, 2, 3, 4, 5, 3, 2, 0))
print("9-tuple tm_zone ->", repr(nine.tm_zone), "tm_gmtoff ->", repr(nine.tm_gmtoff))
eleven = time.struct_time((2020, 1, 2, 3, 4, 5, 3, 2, 0, "XYZ", 3600))
print("11-tuple tm_zone ->", repr(eleven.tm_zone), "tm_gmtoff ->", repr(eleven.tm_gmtoff))
if sys.platform != "win32":
    print("11-tuple strftime %Z ->", repr(time.strftime("%Z", eleven)))
