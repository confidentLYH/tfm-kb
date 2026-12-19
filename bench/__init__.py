"""N1 评测基准包（K1）。

- `schema`    契约与加载（输入/金标准物理分离）
- `seeds`     30 条人工种子
- `variants`  语义等价变异（60 条）
- `reference` 独立参考实现（禁止 import tfm）
- `build`     构建 + 交叉校验 + 冻结哈希
- `score`     FAR / FRR / 覆盖率 / 选择性风险

设计依据：docs/N1_DESIGN.md；手册 V2.0 §20.6–§20.7。
"""
