/* SPDX-License-Identifier: GPL-2.0 */
#include <unistd.h>
#include <signal.h>
static void replace_image(int number)
{
    (void)number;
    execl("/usr/bin/sleep", "sleep", "10", (char *)0);
    _exit(127);
}
int main(void)
{
    signal(SIGUSR1, replace_image);
    for (;;) pause();
}
