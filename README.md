# LLVM BOLT：按热度分配基本块对齐预算

状态：源码补丁、Docker 构建、功能验证、布局审计与实测已完成。实验结果为 **偏斜负载的 `.text` 减少 12.51%，尚未证明稳定提速**。

基线固定为 2026-12-03 核对的 LLVM main 提交 `08c4bb56749a314ddfa966f3addc5b93a2a0c965`。

## 改动

新增选项 `--align-blocks-budget-percent=8`，默认 `0` 关闭。先按主线原逻辑收集对齐候选，当函数代码不少于 256 字节、候选不少于 4 个、计数至少为最热块四分之一的候选合计占累计计数至少 80%、候选最坏填充超过预算时，才按执行次数优先保留预算容纳的候选。预算是函数代码体积的百分比；大于 100 按 100 处理。

该预算约束的是对齐申请的最坏填充上限总和，而不是精确机器地址上的实际填充。关闭选项、不具备合法 profile、非简单函数、未开启块对齐、候选未超预算等情况保留原行为。修改不移动、删除或改写语义指令，仅改变对齐申请。

偏斜负载中，128 个函数共减少 384 个对齐申请。均匀与单操作负载未触发筛选，发射的 `.text` 内容、地址和大小保持一致。不能保证所有触发优化的负载都有运行时间收益，选项默认关闭。

## 实测结果

2026-12-04 在 GitHub Actions Ubuntu 24.04 / AMD EPYC 9V45 / Clang 18.1.3 上完成。进程固定到一个逻辑 CPU，每组随机交错测量 11 次，包含进程启动开销。

|负载|原版中位数/ms|预算 8% 中位数/ms|原版/预算加速比|原版→预算 `.text` 字节|
|---|---:|---:|---:|---:|
|偏斜 skew|60.744|61.231|0.992|49,617 → 43,411|
|均匀 uniform|58.202|58.083|1.002|49,553 → 49,553|
|单操作 single|56.713|56.503|1.004|49,579 → 49,579|
|偏斜训练、均匀执行 shifted_uniform|59.217|58.543|1.012|49,617 → 43,411|

偏斜模式耗时增加 0.80%，分布漂移模式耗时减少 1.14%。这些是本次托管环境的样本中位数，测量范围重叠；机器代码相同的对照也存在计时差异。结果支持对齐申请与 `.text` 节体积减少，不足以证明稳定运行时间改善。`.text` 不等于整个 ELF 文件或全部可执行节：BOLT 还保留了 45,460 字节的 `.bolt.org.text`，因此不能将 12.51% 宣称为完整文件缩减率。

132 条逐次计时均核对输出；55 条功能/布局记录全部通过。独立审计复算 12 组汇总，并核对 8 组布局对照的内容、地址和大小。证据见 [summary.json](results/summary.json)、[raw.jsonl](results/raw.jsonl)、[verification.json](results/verification.json)、[audit.json](results/audit.json) 和 [运行环境](results/environment.json)。[完整 CI](https://github.com/davi0944/bolt-layout-optimization/actions/runs/47271016118)，实验提交为 `f1759a4201d7b0f3436d7533b18ad4c678cdda46`。

## 交付

- [完整设计与实验文档](docs/design.md)
- [Word 实验报告（.doc，无页眉页脚）](output/documents/BOLT对齐预算优化设计与实验报告.doc)
- [Docker 镜像发布页](https://github.com/davi0944/bolt-layout-optimization/releases/tag/course-delivery-2026-12-04)
- [镜像校验值](output/DOCKER_IMAGE_SHA256.txt)

镜像下载后先核对 SHA-256，再执行 `gzip -dc bolt-budget-docker.tar.gz | docker load`，镜像标签为 `bolt-budget:course`。仓库为私有仓库，审阅者需要仓库访问权限。源码、原始数据、profile、实际二进制、日志与报告另有本地提交包；大镜像单独保存。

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

GitHub Actions 工作流负责构建、运行并导出镜像。Actions artifact 保留 14 天；最终镜像另存于上述 Release，并已下载留存。提取 `.text` 采用只读 ELF 解析，避免后处理工具重写被测 ELF。

## 文件

- `patches/align-budget.patch`：对固定主线提交的源码补丁。
- `Dockerfile`：分别编译 stock 与 patched BOLT 的镜像。
- `workloads/generate.py`：无符号整数分支分发工作负载。
- `scripts/experiment.py`：功能校验、布局一致性与随机计时。
- `.github/workflows/experiment.yml`：Linux 编译实验与镜像导出。

本项目由 AI 辅助提出设计、实现与实验，不声称方案为学生独立提出。课程 PDF 对“不能直接采用 AI 生成优化方案”有明确限制，因此当前成果不能声称满足这一项；提交者应如实披露并核实课程接受范围。原始课件不随仓库上传，也不自动发送邮件。
