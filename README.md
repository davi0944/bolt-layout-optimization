# LLVM BOLT：按热度分配基本块对齐预算

状态：实现与实验设施已准备，编译、正确性与性能结果待 CI 验证，当前不宣称性能提升。

基线固定为 2026-12-03 核对的 LLVM main 提交 `08c4bb56749a314ddfa966f3addc5b93a2a0c965`。

## 改动

新增选项 `--align-blocks-budget-percent=8`，默认 `0` 关闭。先按主线原逻辑收集对齐候选，当函数代码不少于 256 字节、候选不少于 4 个、计数至少为最热块四分之一的候选合计占累计计数至少 80%、候选最坏填充超过预算时，才按执行次数优先保留预算容纳的候选。预算是函数代码体积的百分比；大于 100 按 100 处理。

该预算约束的是对齐申请的最坏填充上限总和，而不是精确机器地址上的实际填充。关闭选项、不具备合法 profile、非简单函数、未开启块对齐、候选未超预算等情况保留原行为。修改不移动、删除或改写语义指令，仅改变对齐申请。

是否有效依赖真实布局和前端瓶颈，需要实测。热点偏斜的多分支分发器是验证负载；均匀分布与单一操作模式用于暴露局限。不能保证所有触发优化的负载都有收益。

## 复现

```bash
docker build --build-arg JOBS=2 -t bolt-budget:course .
mkdir results-local
docker run --rm -v "$PWD/results-local:/results" bolt-budget:course
docker save bolt-budget:course | gzip > bolt-budget-docker.tar.gz
```

BOLT 工具本身以 -O0 构建以控制编译成本；被测 C 负载仍以 -O2 编译，计时不包括 BOLT 优化工具的运行。

镜像包含未修改与修改后的 llvm-bolt、源代码 patch、负载生成器和测试脚本。首次构建需要联网下载 LLVM 源码与 Ubuntu 软件包；构建需数十分钟，建议至少 16 GiB 内存与 25 GiB 可用空间。Linux x86-64 实验；不要求 perf 权限，profile 用 BOLT 插桩采集。

正式实验生成 128 个函数，每函数 128 个操作分支，每次调用执行 64 个内部操作；偏斜模式约 70% 选择操作 0。实验比较 stock、patched 选项关闭、patched 预算 8% 三种二进制，覆盖偏斜、均匀、单操作及偏斜训练后均匀执行的分布漂移；随机交错计时，每组 11 次并核对输出。检查 disabled 与 stock 的 `.text` 哈希，以及无 profile、未开启块对齐、未超预算、小函数条件下开启选项的 `.text` 等同性。容器保存原始计时、汇总、校验、profile、输出二进制和日志。计时包含进程启动，不能当作只测内核的结果。

GitHub Actions 工作流负责构建、运行并导出镜像 artifact。artifact 目前保留 14 天；最终交付须下载留存，不能只交会过期的链接。

## 文件

- `patches/align-budget.patch`：对固定主线提交的源码补丁。
- `Dockerfile`：分别编译 stock 与 patched BOLT 的镜像。
- `workloads/generate.py`：无符号整数分支分发工作负载。
- `scripts/experiment.py`：功能校验、布局一致性与随机计时。
- `.github/workflows/experiment.yml`：Linux 编译实验与镜像导出。

本项目由 AI 辅助提出设计、实现与实验，不声称方案为学生独立提出。课程 PDF 对“不能直接采用 AI 生成优化方案”有明确限制，因此当前成果不能声称满足这一项；提交者应如实披露并核实课程接受范围。原始课件不随仓库上传，也不自动发送邮件。
