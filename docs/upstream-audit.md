# 主线核查记录

核查日期：2026-12-03。固定 main 提交：08c4bb56749a314ddfa966f3addc5b93a2a0c965（git ls-remote 官方源取得）。

读取固定提交的 bolt/lib/Passes/Aligner.cpp、bolt/lib/Utils/CommandLineOpts.cpp、bolt/include/bolt/Utils/CommandLineOpts.h。现有 alignBlocks 逐块使用 profile、fall-through、最小块大小判定，未在该函数中设置本方案的函数级累计填充预算。

在 llvm/llvm-project 代码搜索中，查询 align-blocks-budget-percent 与组合 AlignBlocks budget 均未返回匹配。组合 align budget 的结果涉及 AMDGPU、X86 bundle padding、LongJmp thunk 等机制，不能仅因也出现 budget 一词就判为同一策略。

这是在固定基线与上述搜索范围上的工程核查，不是对所有历史分支、PR、论文或未来 main 的排他性新颖性证明。

本地已获取该固定提交的 BOLT 源码，git apply --check 成功；应用后三个文件的 git diff --check 无空白错误。对 bolt/lib/Passes 和命令行定义进行 budget 搜索，除本补丁外只见 LongJmp thunk budget，其处理对象不同。
