// dma_heap_alloc.c — 通过 dma-heap 分配大块 DMA 缓冲，观察 CmaFree/MemFree 变化
// 编译（TARGET）: gcc -O2 -o dma_heap_alloc dma_heap_alloc.c
// 用法: ./dma_heap_alloc [heap_path] [size_MB] [count]
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <linux/dma-heap.h>

static void meminfo(const char *tag)
{
    FILE *f = fopen("/proc/meminfo", "r");
    char line[256];
    printf("  [%-10s]", tag);
    if (!f) { printf("(no meminfo)\n"); return; }
    while (fgets(line, sizeof line, f)) {
        if (!strncmp(line, "MemFree:", 8) || !strncmp(line, "MemAvailable:", 13) ||
            !strncmp(line, "CmaTotal:", 9) || !strncmp(line, "CmaFree:", 8)) {
            line[strcspn(line, "\n")] = 0;
            printf(" %s |", line);
        }
    }
    printf("\n");
    fclose(f);
}

int main(int argc, char **argv)
{
    const char *heap = (argc > 1) ? argv[1] : "/dev/dma_heap/system";
    size_t mb = (argc > 2) ? (size_t)atol(argv[2]) : 8;
    int n = (argc > 3) ? atoi(argv[3]) : 6;
    int fds[64];
    int cnt = 0;

    printf("heap=%s  block=%zuMB  count=%d\n", heap, mb, n);
    meminfo("before");

    for (int i = 0; i < n && i < 64; i++) {
        int hfd = open(heap, O_RDWR | O_CLOEXEC);
        if (hfd < 0) { printf("open(%s) fail: %s\n", heap, strerror(errno)); break; }

        struct dma_heap_allocation_data d;
        memset(&d, 0, sizeof d);
        d.len = mb << 20;
        d.fd_flags = O_RDWR | O_CLOEXEC;

        if (ioctl(hfd, DMA_HEAP_IOCTL_ALLOC, &d) < 0) {
            printf("alloc #%d FAIL: %s\n", i + 1, strerror(errno));
            close(hfd);
            break;
        }
        close(hfd);

        void *p = mmap(NULL, d.len, PROT_READ | PROT_WRITE, MAP_SHARED, d.fd, 0);
        if (p == MAP_FAILED) {
            printf("alloc #%d ok(fd=%u) but mmap fail: %s\n", i + 1, d.fd, strerror(errno));
        } else {
            memset(p, 0xA5, d.len);   /* 触碰页面，确保真正落地 */
            munmap(p, d.len);
            printf("alloc #%d ok  fd=%u  len=%lluKB\n", i + 1, d.fd,
                   (unsigned long long)(d.len >> 10));
        }
        fds[cnt++] = (int)d.fd;
        meminfo("after");
    }

    printf("== holding %d blocks, 共约 %d MB ==\n", cnt, cnt * (int)mb);
    meminfo("holding");
    printf("(退出即释放)\n");
    for (int i = 0; i < cnt; i++) close(fds[i]);
    return 0;
}
