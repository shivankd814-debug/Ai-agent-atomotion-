"""Bounded tools available to the personal agent. No arbitrary shell or device access."""
import ast, operator, ipaddress, socket
from urllib.parse import urlparse
import httpx
from .research import search_web
from .store import remember, recall_memories

def _calculate(expression: str):
    if len(expression) > 200:
        raise ValueError("Expression too long")
    tree = ast.parse(expression, mode="eval")
    ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
           ast.Mod: operator.mod, ast.Pow: operator.pow, ast.USub: operator.neg,
           ast.UAdd: operator.pos}
    def visit(n):
        if isinstance(n, ast.Expression): return visit(n.body)
        if isinstance(n, ast.Constant) and type(n.value) in (int, float): return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in ops:
            a,b=visit(n.left),visit(n.right)
            if isinstance(n.op, ast.Pow) and abs(b)>8: raise ValueError("Exponent too large")
            value=ops[type(n.op)](a,b)
            if abs(value)>10**15: raise ValueError("Result too large")
            return value
        if isinstance(n, ast.UnaryOp) and type(n.op) in ops: return ops[type(n.op)](visit(n.operand))
        raise ValueError("Only basic arithmetic is allowed")
    return visit(tree)

def _public_url(url):
    p=urlparse(url)
    if p.scheme not in ("http","https") or not p.hostname: raise ValueError("Only public HTTP(S) URLs are allowed")
    if p.username or p.password: raise ValueError("Credentials in URLs are not allowed")
    try:
        infos=socket.getaddrinfo(p.hostname,None)
        for info in infos:
            ip=ipaddress.ip_address(info[4][0])
            if not ip.is_global: raise ValueError("Private or local network addresses are blocked")
    except socket.gaierror:
        raise ValueError("Host could not be resolved")
    return url

async def run_tool(name, args):
    if name=="web_search":
        q=str(args.get("query",""))[:350]
        if not q.strip(): return {"error":"Search query is required"}
        return {"results":search_web(q)}
    if name=="calculate":
        try: return {"result":_calculate(str(args.get("expression","")))}
        except Exception as e: return {"error":str(e)}
    if name=="remember":
        fact=str(args.get("fact","")).strip()[:1000]
        if not fact: return {"error":"Memory text is empty"}
        remember(fact)
        return {"saved":True,"fact":fact}
    if name=="recall_memory":
        return {"memories":recall_memories(str(args.get("query",""))[:300],limit=8)}
    if name=="read_webpage":
        url=_public_url(str(args.get("url","")))
        try:
            async with httpx.AsyncClient(timeout=12,follow_redirects=False,headers={"User-Agent":"PersonalAgent/1.0"}) as client:
                r=await client.get(url)
                if 300<=r.status_code<400: return {"error":"Redirects are not followed for safety; open the destination URL directly."}
                r.raise_for_status()
                content_type=r.headers.get("content-type","")
                if "text" not in content_type and "json" not in content_type: return {"error":"URL did not return text or JSON"}
                return {"url":url,"status":r.status_code,"content":r.text[:12000]}
        except Exception as e: return {"error":f"Page fetch failed: {type(e).__name__}"}
    return {"error":"Unknown tool"}
