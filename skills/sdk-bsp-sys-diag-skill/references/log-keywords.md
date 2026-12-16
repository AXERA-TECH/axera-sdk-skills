# 日志关键字判读

扫描结果是线索，不代替调用链和时间证据。

| 关键字 | 可确认的事实与下一步 |
|---|---|
| ax_cmm_free / Block not found | 该次按地址释放查找失败；可能是错误参数、重复释放或生命周期错误，不能单凭该行区分，更不能证明硬挂机制 |
| BlockId invalid / handle2physaddr / handle2poolid / getblockviraddr failed | 句柄查询异常；检查参数、Pool 生命周期与释放后使用 |
| giveback_to_pool / frame node virt get fail | 归还相关线索，需看实际错误及 BlkId，函数名出现本身不证明失败 |
| blocks are not free / should not be unregistered | 退出时仍有未释放块；区分正常持有、退出顺序和泄漏 |
| CMM partition memory isn't enough / ax_block_alloc failed / mem agent malloc failed | 分配失败；核对分区、容量、连续空间和申请 |
| Pool init(...) failed / Creat user pool fail / create pool failed | 池创建失败，查看底层原因 |
| 0x800B0018 / 0x800B0118 / 0x80070218 | CMM / Pool / VENC NOMEM，不能单码认定静态分区过小 |
| 0x80110118 / 0x80110180 | 有 VIN 实现时分别为 VIN NOMEM / 通用 VIN_FAILED；后者不是 NOMEM 确认信号 |
| BufFull / bBuffFull / 0x80070221 | 区分模块、表头和数值；VENC 错误码为缓冲满线索，音频统计不得混用 |
| StopRecvPic / Deinit / Destroy | 阶段线索，不是故障本身 |

保留文件名、行号、时间及上下文；提取 phyaddr（含空格变体）、BlockId、u32BlkId，不截断 64 位地址。地址复用时必须按分配实例和时序关联。见 [内存定界](nomem-diagnosis.md) 与 [证据分级](root-cause-decision-tree.md)。
