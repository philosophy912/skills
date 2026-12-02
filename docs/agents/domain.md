# 领域文档

工程类 skill 在勘察代码库时应当如何消费本仓库的领域文档。

## 勘察前，先读这些

- 根目录的 **`GLOSSARY.md`**，或
- 根目录的 **`GLOSSARY-MAP.md`**（若存在）：它指向每个 context 各自的 `GLOSSARY.md`，读与主题相关的那些。
- **`docs/adr/`**：读与你即将改动的区域相关的 ADR。multi-context 仓库还要看 `src/<context>/docs/adr/` 里的 context 级决策。

这些文件不存在时，**静默继续**。不要提示缺失，也不要主动建议创建。`/domain-modeling` skill（经 `/grill-with-docs` 和 `/improve-codebase-architecture` 进入）会在术语或决策真正落定时惰性创建它们。

## 文件结构

single-context 仓库（绝大多数仓库）：

```
/
├── GLOSSARY.md
├── docs/adr/
│   ├── 0001-event-sourced-orders.md
│   └── 0002-postgres-for-write-model.md
└── src/
```

multi-context 仓库（根目录存在 `GLOSSARY-MAP.md`）：

```
/
├── GLOSSARY-MAP.md
├── docs/adr/                          ← 系统级决策
└── src/
    ├── ordering/
    │   ├── GLOSSARY.md
    │   └── docs/adr/                  ← context 级决策
    └── billing/
        ├── GLOSSARY.md
        └── docs/adr/
```

## 使用词汇表的说法

当输出提到领域概念时（issue 标题、重构提案、假设、测试名），使用 `GLOSSARY.md` 定义的术语。不要漂移到词汇表明确避开的同义词。

需要的概念还不在词汇表里，这是一个信号：要么你在发明项目不用的语言（请重新考虑），要么存在真实缺口（记下来交给 `/domain-modeling`）。

## 标记 ADR 冲突

输出与现有 ADR 矛盾时，显式指出而不是默默推翻：

> _与 ADR-0007（event-sourced orders）矛盾，但值得重开，因为……_
