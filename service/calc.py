import ast,math,operator as op
def calc(s):
 ops={ast.Add:op.add,ast.Sub:op.sub,ast.Mult:op.mul,ast.Div:op.truediv,ast.Pow:op.pow,ast.Mod:op.mod,ast.FloorDiv:op.floordiv}
 def visit(x):
  if isinstance(x,ast.Constant) and type(x.value) in (int,float):v=x.value
  elif isinstance(x,ast.UnaryOp) and isinstance(x.op,(ast.USub,ast.UAdd)):v=(-1 if isinstance(x.op,ast.USub) else 1)*visit(x.operand)
  elif isinstance(x,ast.BinOp) and type(x.op) in ops:
   a,b=visit(x.left),visit(x.right)
   if isinstance(x.op,ast.Pow) and abs(b)>50:raise ValueError()
   v=ops[type(x.op)](a,b)
  else:raise ValueError()
  if type(v) not in (float,int) or abs(v)>1e90 or not math.isfinite(v):raise ValueError()
  return v
 if len(s)>250:raise ValueError()
 return visit(ast.parse(s,mode='eval').body)
