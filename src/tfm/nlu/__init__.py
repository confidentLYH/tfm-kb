"""问法归一（N73 / D-88）：把人话读成"这道题在问什么"。

对外只三个东西：

- `read(text)` → `Reading`：读到了什么（没有 verdict，不做判定）；
- `slots_of(reading)`：缺的槽位，直接给澄清与补全层；
- `retry(text, res, again)`：只对"原来没给出结论"的结果做一次归一重判。

典型用法（`explain.answer` 里就是这么接的）：

    res = _answer_once(text, ...)          # 原管线，一个字不改
    res = retry(text, res, lambda s: _answer_once(s, ...))
"""

from .retry import KIND_CN, retry
from .utterance import Reading, read, slots_of

__all__ = ["Reading", "read", "slots_of", "retry", "KIND_CN"]
