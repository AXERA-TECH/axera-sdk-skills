# 日志采集：先识别项目和实际配置

## 运行期

SDK 自研驱动/应用日志由 `logserviced` 汇集，`logmesg` 查看近期日志；Linux 原生日志由 `klogd → syslogd`（部分 Debian 为 rsyslog）落盘，`dmesg` 补充原生内核环形缓冲。两条链路都要采集，dmesg 不保证包含 SDK 日志。

先读取 `ps`、`command -v logmesg`、`command -v dmesg`、`cat /proc/ax_proc/logctl`，确认工具、服务和模块等级。查看服务参数、`/etc/logservice.conf`、`/etc/syslog.conf`，Debian 查看相应 rsyslog 配置；若服务指定其他配置，使用实际文件。

SDK 当前日志按 `<LOG_SERVICE_path>/AXSyslog/syslog/` 拼接（`rootfs/logservice/logserviced_flash.c`）。保存目录、符号链接、挂载和轮转文件信息，不只收一个最新文件。

| 已核对项目 | 日志位置与限制 |
|---|---|
| 8860 rootfs_extend 默认 | LOG_SERVICE_path=/opt/data，SDK 日志 `/opt/data/AXSyslog/syslog/` |
| 615 nor | SDK 实际 `/tmp/data/AXSyslog/syslog/`，rcS 链接到 `/opt/data/AXSyslog/syslog`；重启前导出 |
| 普通 615/8860 syslog.conf | 原生日志 `/opt/data/AXSyslog/kernel/kernel.log` 和 `user.log` |
| 615 fastemmc syslog.conf | 原生日志 `/customer/data/AXSyslog/kernel/`；SDK 路径另查 logservice 配置 |
| 615 fastnor logger.sh | 启动日志副本 `/tfcard/bootlogs/0/boot_syslog`，改写根路径后 SDK 日志 `/tfcard/bootlogs/0/AXSyslog/syslog/` |

复现前后采集（先确认节点存在；X6 节点尚未验证，临时文件要及时导出）：
```sh
cat /proc/ax_proc/mem_cmm_info > /tmp/cmm_before.txt
cat /proc/ax_proc/pool > /tmp/pool_before.txt
```
记录时间和触发动作，复现后用不同文件名保存；FreeCnt/引用积压应连续采样。保留串口完整日志、应用 stdout/stderr。

## 调整日志等级

先保存 logctl 原状态，按节点帮助确认语法；只调整相关模块，采集完成后恢复。例如已核对的 615 Linux 4.19 / 8860 Linux 6.18：
```sh
echo klog 11 7 > /proc/ax_proc/logctl
echo ulog 13 7 > /proc/ax_proc/logctl
echo ulog console > /proc/ax_proc/logctl
```
SYS=11、IVPS=13，其他 ID 按实际头文件/节点；console 是输出终端，不保证物理串口。当前解析器还支持 klog file/uart。动态修改只当前启动有效；持久配置按 DTS、服务参数和 `/etc/logservice.conf`，不要照旧文档假定存在 ax_syslog.conf。

## 挂死和复位

提前准备串口与日志导出。pstore/ramoops 仅在确认目标内核配置、后端、保留内存、挂载和复位保持性后使用；仅开 CONFIG_PSTORE 不够。已查多个默认工程未启用，不应要求用户必然能提供 pstore。

若已配置，复位后枚举 `/sys/fs/pstore/` 的实际文件，导出 console/oops 等记录；RAM 记录通常不能跨断电。硬挂可能没有机会写栈，不能承诺完整 backtrace。不要在无法输入命令后才让用户执行调试命令。没有栈时继续用日志、时序和代码建立证据。
