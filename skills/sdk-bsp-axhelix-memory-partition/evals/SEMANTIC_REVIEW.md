# 两阶段评测协议

case assert.sh 只检查文件及客观锚点，通过不代表完整 eval 通过。完整结果由 scripts/verify_eval_assertions.py 合并确定性检查和独立评审：0=通过，1=失败，2=未完成。缺少评审不能通过。

审计代理先按 case.yaml、fixtures 和 skill 完成报告，冻结 SHA256。另一独立评审代理读取原题、原始配置/日志素材、skill 和 semantic-rubric.json，逐条评价 common + 对应用例 criteria。不得把历史结论或 regex 输出当答案，不改报告。任意准确同义表达均可；判断否定词、指代、因果和语境。遗漏必需内容才判总体失败；advisory 不满足仅记录改进建议。按原题和实际证据判断适用性，不要求未涉及的采集方式或背景知识。每项引用原报告原句并解释理由；遗漏项引用最相关段落并说明缺失。

评审 JSON：
```json
{"case":"ddr-cmm-default","report_sha256":"完整报告SHA256","reviewer":"独立代理标识","independent":true,"criteria":{"evidence":{"passed":true,"evidence":["报告原句"],"reason":"结合原题解释为什么满足或不满足"}}}
```
criteria 必须包含 rubric 的所有键（含建议项）；level 由冻结的 rubric 决定，评审不能改。评审身份必须由编排者保证不同于审计者；工具仅校验声明、完整性、引用及hash，不能自动证明独立性或语义正确性。

运行 `python3 scripts/verify_eval_assertions.py --case <case> --file <report> --review <review.json> --json-out <result.json>`。每项失败须保留，不按测试重写报告。结果字段分别为 deterministic_checks、semantic_review、status。

校准必须包括：OS_MEM_SIZE 与 CMM 起点的换算；adaptive/anonymous 的 64 位地址与容量；`_L2` 档位不混用默认地址；`mem=` 只限量、不新增 memory bank。这些不能仅凭词是否出现判断，需结合原题与所给配置。

CI 中 axap-eval 执行第一阶段，成功后由 scripts/run_semantic_reviews.py 按 suite 的 all/smoke 预期集合启动独立 OpenCode 评审。每份报告使用新进程、新会话及隔离目录，禁止工具访问；输入仅含原题、fixtures、skill 参考、rubric 和本轮报告。每次超时 240 秒，并发 2，不重试评分。全量共 2 次审计 + 2 次评审（suite 的 max_agent_runs 只限制 axap-eval 阶段），workflow 上限 15 分钟。校验报告 SHA256、原文引用和全部条目后汇总；通过返回 0，语义失败返回 1，缺失/异常返回 2。评审和合并结果保存在 artifacts/ci/eval/semantic，日志输出报告和裁决，summary.md 追加最终状态；axap-eval 自带的 report.junit.xml 仅代表第一阶段。禁止用旧报告的 review 替代当前产物。历史 evals.json 只保留题目和素材索引，评分以 semantic-rubric.json 为准。

旧版 --workspace 自动扫描和正则评分已移除；批量编排应显式列出 suite 的预期case，逐项调用合并工具，核对数量和状态。--eval-id 支持1–2，映射以semantic-rubric.json为准；--deterministic-only仅用于首阶段，不产生总体通过。

## 稳定性验证

每case独立新上下文运行5次，共10份；审计者只接触skill和该case原始输入，不读rubric或历史报告。运行前冻结skill、用例、rubric、合并器和执行设置，记录文件SHA256；本轮期间不修改。每份由独立评审者评分。争议失败交第二独立评审者盲审，保留两份结果与复核理由，不以多数票抹去真实失败。必需项10/10才满足本轮目标；建议项单独统计。若需修改，结束当前版本测试，创建新冻结版本重新验证，不回写旧成绩。
