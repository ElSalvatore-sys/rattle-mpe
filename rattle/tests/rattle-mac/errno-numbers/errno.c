// SPDX-License-Identifier: Apache-2.0
// The calls of main.rt, made from C: each line is the call and errno.
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/uio.h>
#include <unistd.h>

static void show(const char *name, long result) {
  printf("%s %d\n", name, result < 0 ? errno : 0);
}

int main(void) {
  int pair[2];
  char first[4], second[4];
  static char block[4096];
  struct iovec two[2] = {{first, 4}, {second, 4}};
  struct iovec one = {first, 4}, out = {block, sizeof block};
  if (socketpair(AF_UNIX, SOCK_STREAM, 0, pair) || fcntl(pair[0], F_SETFL, O_NONBLOCK)) return 1;
  show("read", read(pair[0], first, 4));
  show("readv", readv(pair[0], two, 2));
  show("readv-fd", readv(pair[0], &one, 1));
  struct msghdr message;
  memset(&message, 0, sizeof message);
  char address[16];
  message.msg_name = address, message.msg_namelen = sizeof address, message.msg_iov = &one, message.msg_iovlen = 1;
  show("recvmsg", recvmsg(pair[0], &message, 0));
  show("preadv-socket", preadv(pair[0], &one, 1, 0));
  while (write(pair[0], block, sizeof block) >= 0) {}
  show("write-full", -1);
  show("writev-full", writev(pair[0], &out, 1));
  memset(&message, 0, sizeof message);
  message.msg_iov = &out, message.msg_iovlen = 1;
  show("sendmsg-full", sendmsg(pair[0], &message, 0));

  int ends[2];
  if (pipe(ends)) return 1;
  show("preadv-pipe", preadv(ends[0], &one, 1, 0));
  struct iovec abc = {"abc", 3};
  show("pwritev-pipe", pwritev(ends[1], &abc, 1, 0));

  if (symlink("round-b", "round-a") || symlink("round-a", "round-b")) return 1;
  show("link-loop", open("round-a", O_RDONLY));
  char name[301];
  memset(name, 'x', 300), name[300] = 0;
  show("long-name", open(name, O_WRONLY | O_CREAT, 0666));
  if (mkdir("full", 0777) || close(open("full/file", O_WRONLY | O_CREAT, 0666))) return 1;
  show("not-empty", rmdir("full"));

  struct sockaddr_in here;
  memset(&here, 0, sizeof here);
  here.sin_family = AF_INET, here.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  socklen_t size = sizeof here;
  int listener = socket(AF_INET, SOCK_STREAM, 0), other = socket(AF_INET, SOCK_STREAM, 0);
  if (bind(listener, (struct sockaddr *)&here, size) || listen(listener, 1)
      || getsockname(listener, (struct sockaddr *)&here, &size)) return 1;
  show("in-use", bind(other, (struct sockaddr *)&here, size));
  close(listener), close(other);
  show("refused", connect(socket(AF_INET, SOCK_STREAM, 0), (struct sockaddr *)&here, size));
  return 0;
}
