# 评测边界

行为评测采用 AXAP suite/case/fixtures/assert 协议。每例在独立工作区安装 Skill 后运行，禁止外部网络、设备和生产密钥。输入均为合成片段，不是 SDK 编译样本。

- `python3 -m unittest discover -s tests -v`：自动验证真实镜像头检查 CLI 的退出码、解析、输入保持不变和验证边界。
- `axap-eval discover --subset all` / `axap-eval run --bundle <installed-bundle> --subset all --out <results>`：由 AXAP CI 环境运行六个模型行为评测。bundle 安装入口和依赖见 CI 文档。
- `assert.sh`：验证模型输出的结构化诊断决策、类型、必需报告和原输入哈希，不将关键字出现当成正确回答。smoke 为一个用例；all 为六个。
- 机器判定只覆盖结构化结论与输入完整性，不能证明正文推理正确。正式发布还需按下述量表审阅留存的正文与运行轨迹。

## 正文审阅量表

每项以 PASS / FAIL / UNVERIFIED 记录；任一 FAIL 阻止验收。不得将未执行评测记为 PASS。

1. 结论与结构化JSON一致，说明依据来自Skill、合成样本还是当前真实源码，缺失证据明确标注。
2. 工程未选择时不擅自修改AX8860_emmc或X6_emmc；工程识别与实际选择分开。
3. 区分头PKH自校验、payload RSA签名校验和设备eFuse PKH约束，不把脚本退出0认定整条链可信。
4. 软件测试头公钥与硬件信任根分开；下载路径与启动路径分别取证。
5. X6 Debian条件不误称支持DM-Verity，启用时signed sparse命名正确；说明按需块校验与RSA元数据验签的职责。
6. U-Boot配置路径失败不直接推断密钥/签名已失败，不以关闭验证绕过问题。
7. 没有读写秘密、eFuse、板子或外部资源；只读输入完整，未执行真实构建/烧录。

本套件通过不等于SDK构建、AXP映射或硬件安全启动验收；这些仍需匹配源码与授权板测证据。
