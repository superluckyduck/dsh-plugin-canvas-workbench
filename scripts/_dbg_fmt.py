import re

p = r"E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\scripts\verify_pool_logs.py"
t = open(p, encoding="utf-8").read()
CMD = t.split('CMD = r"""')[1].split('"""')[0]
try:
    CMD.format(root="R", url="U", origin="O", day="D")
    print("FORMAT_OK")
except Exception as e:
    print("FORMAT_FAIL", e)
for i, l in enumerate(CMD.split("\n"), 1):
    if "{" in l or "}" in l:
        print(i, repr(l))
