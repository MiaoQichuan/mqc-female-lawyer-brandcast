# 可运行示例

这三个文件是**唯一的真相源**：改了排版引擎，先拿它们跑一遍看有没有走样。
`tests/run_checks.py` 直接从这里加载，不另外维护一份 fixtures——两份会走样，
而走样的那份永远是没人看的那份。

| 文件 | 格式 | 覆盖到什么 |
|---|---|---|
| `wechat9-yin-yang-contract.json` | wechat9 | 八股七段、菱形氛围层、法条卡在第 5 张、提纲式正文、图内叠字 |
| `xhs-yin-yang-contract.json` | xhs | 七种版式路由、尾页作者卡、填充度 |
| `wechat-yin-yang-contract.json` | wechat | 两张封面 + 正文插图组、1:1 安全区 |

跑法：

```
python3 scripts/pick.py     examples/wechat9-yin-yang-contract.json -o /tmp/p.json
python3 scripts/compose.py  /tmp/p.json -o /tmp/out
python3 scripts/selfcheck.py /tmp/p.json /tmp/out
```

示例里的法条 `verified` 是 `false`，这是故意的——用来验证未核实清单会在命令行输出。
不要把它改成 `true`。
