import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.main import build
from app import dashboard as d
env, store, broker, http, llm = build()
v = d.gather(store, broker)
out = sys.argv[1]
for name, fn in (("karthik", d.render_karthik), ("family", d.render_family), ("anand", d.render_anand)):
    open(os.path.join(out, name + ".html"), "w").write(fn(v))
print("rendered", len(v["positions"]), "positions, equity", v["equity"])
