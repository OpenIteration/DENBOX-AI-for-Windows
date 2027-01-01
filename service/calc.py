"""The calculator behind “calculate …”, and behind the sums that a work order or a team checks. It counts with exact fractions: 0.1+0.2 is 0.3."""
import ast, datetime, math, operator as op, re
from fractions import Fraction
F = Fraction


def _count(s):
    ops = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv, ast.Pow: op.pow, ast.Mod: op.mod, ast.FloorDiv: op.floordiv}
    def visit(x):
        if isinstance(x, ast.Constant) and type(x.value) in (int, float): v = Fraction(repr(x.value))
        elif isinstance(x, ast.UnaryOp) and isinstance(x.op, (ast.USub, ast.UAdd)): v = (-1 if isinstance(x.op, ast.USub) else 1) * visit(x.operand)
        elif isinstance(x, ast.BinOp) and type(x.op) in ops:
            a, b = visit(x.left), visit(x.right)
            if isinstance(x.op, ast.Pow):
                if abs(b) > 50: raise OverflowError
                if b.denominator != 1:
                    if a < 0: raise ValueError
                    a, b = float(a), float(b)
            v = ops[type(x.op)](a, b)
            if isinstance(v, float): v = Fraction(repr(v)) if math.isfinite(v) else None
        else: raise ValueError
        if v is None or abs(v) > 10**90: raise OverflowError
        return v if v.denominator.bit_length() < 2000 else Fraction(repr(float(v)))   # so many digits that nobody reads them
    if len(s) > 250: raise ValueError
    return visit(ast.parse(s.strip(), mode='eval').body)


def calc(s):
    """The value of a sum in digits, as an int or a float, or ValueError, ZeroDivisionError or OverflowError."""
    v = _count(s); return int(v) if v.denominator == 1 else float(v)


def answer(s):
    """What the owner reads for “calculate …”, or None if this is no sum that the calculator reads: then the model answers."""
    m = re.fullmatch(r'(.+?)([-+])\s*(\d+(?:\.\d+)?)\s*%\s*', s, re.S); more = m and '%' not in m[1]   # 200+10% means ten per cent of the 200, as on a calculator
    t = '(%s)*(100%s%s)/100' % (m[1], m[2], m[3]) if more else re.sub(r'(\d+(?:\.\d+)?)\s*%(?=\s*(?:[*/)]|$))', r'(\1/100)', s)
    if re.search(r'%\s*[-+]', s) or not more and re.search(r'[-+]\s*\(\d+(?:\.\d+)?/100\)', t): return None   # per cent of what?
    try: v = _count(t)
    except ZeroDivisionError: return 'Nothing can be divided by zero.'
    except OverflowError: return 'That goes beyond what the calculator can work out.'
    except (ValueError, SyntaxError, RecursionError, MemoryError, TypeError): return None
    if v.denominator == 1: return str(int(v))
    f = float(v); out = '%.12g' % f
    if 'e' in out or '.' not in out: return out
    return out + '0' if len(out.split('.')[1]) == 1 and re.search(r'(?<!\d)\d+\.\d\d(?!\d)', s) else out   # money keeps its two places


# ---- a whole message that is only a sum, a conversion or a question for the date (coordinator.py): the program answers it, because a small model gives wrong figures as fact.
# Every pattern has to fit the message from its first to its last word. What does not fit, or can mean something else (“9/11”, “4x4”, a phone number), goes on to the model.
_NUM=r'\d+(?:[.,]\d+)*'
_DE=re.compile(r"\b(?:was|wie ?viele?n?|sind|ist|ergibt|macht|rechne|berechne|wandle|mal|geteilt|durch|von|hoch|wurzel|prozent|euro|bitte|welche[rsnm]?|heute|uhr|spät|datum|tage?|bis|nach|um|und|ein(?:e[rnms]?)?|meilen?|pfund|zoll|fu(?:ß|ss)|unzen?|stunden?|minuten|sekunden|wochen?|kilometern?|zentimetern?|metern?|grad|gramm|litern?|zentner|tonnen?|seemeilen?|knoten|morgen|gestern)\b",re.I)
_CURRENCY={'$':'$','€':'€','£':'£','dollar':'$','dollars':'$','bucks':'$','euro':'€','euros':'€'}
class Zero(Exception):pass
def german(t):
 return bool(_DE.search(t)) and not re.search(r"\b(?:what(?:['’]?s)?|how|many|much|is|are|the|of|times|divided|by|convert|calculate|compute|evaluate|to|into|miles?|feet|pounds?|ounces?|hours?|days?)\b",t,re.I)
def number(s,de=False):
 """The value of a number as people write it, or None: 1,234.5 and 1.234,5, and 26.2 in any language. “1.234” is a thousand and more in a German message, “1,234” in every other."""
 if re.fullmatch(r'0\d.*',s) and not re.match(r'0[.,]',s) or not re.fullmatch(_NUM,s):return None
 if '.' in s and ',' in s:
  point=max('.,',key=s.rfind);group='.,'.replace(point,'')
  if s.count(point)>1 or not re.fullmatch(r'\d{1,3}(?:%s\d{3})+%s\d+'%(re.escape(group),re.escape(point)),s):return None
  return F(s.replace(group,'').replace(point,'.'))
 for c in '.,':
  if c in s:
   grouped=re.fullmatch(r'[1-9]\d{0,2}(?:%s\d{3})+'%re.escape(c),s)
   if grouped and (s.count(c)>1 or (c=='.')==de):return F(s.replace(c,''))
   return F(s.replace(c,'.')) if s.count(c)==1 else None
 return F(s)
def shown(v,de=False,places=10,keep=0):
 """(the number in words of the language, whether it is exact). keep: decimals that stay, as for money."""
 v=F(v);exact=True;scale=10**places;n=v*scale
 if n.denominator!=1:exact=False;n=F(round(n))
 whole,part=divmod(abs(int(n)),scale);tail=str(part).zfill(places).rstrip('0') if places else '';tail=tail.ljust(keep,'0') if tail or keep and v.denominator!=1 else ''
 text=f'{whole:,}'+('.'+tail if tail else '')
 if de:text=text.translate(str.maketrans('.,',',.'))
 return ('-' if n<0 else '')+text,exact
class _Sum:
 """Reads the tokens of a sum and works it out in exact fractions."""
 def __init__(self,tokens):self.t,self.i,self.near=tokens,0,False
 def next(self,*of):
  if self.i<len(self.t) and self.t[self.i] in of:self.i+=1;return self.t[self.i-1]
 def all(self):
  v,_=self.plus()
  if self.i!=len(self.t):raise ValueError()
  return v
 def plus(self):
  v,p=self.times()
  while o:=self.next('+','-'):
   w,q=self.times();w=v*w if q and not p else w;v,p=(v+w if o=='+' else v-w),False   # 200 + 10%: ten percent of the 200
  return v,p
 def times(self):
  v,p=self.sign()
  while o:=self.next('*','/','of','off'):
   w,_=self.sign()
   if o in ('of','off') and not p:raise ValueError()
   if o=='/' and not w:raise Zero()
   v=v*w if o in ('*','of') else v/w if o=='/' else w*(1-v);p=False
  return v,p
 def sign(self):
  if self.next('-'):v,p=self.sign();return -v,p
  return self.power()
 def power(self):
  v=self.atom()
  if self.next('^'):
   e,_=self.sign()
   if e.denominator!=1 or abs(e)>200:raise ValueError()
   if not v and e<0:raise Zero()
   v=v**int(e)
  if len(str(v.numerator))+len(str(v.denominator))>90:raise ValueError()
  if self.next('%'):return v/100,True
  return v,False
 def atom(self):
  if self.i>=len(self.t):raise ValueError()
  x=self.t[self.i];self.i+=1
  if isinstance(x,F):return x
  if x=='(':
   v,_=self.plus()
   if not self.next(')'):raise ValueError()
   return v
  if x=='sqrt':
   v=self.atom()
   if v<0:raise ValueError()
   a,b=math.isqrt(v.numerator),math.isqrt(v.denominator)
   if a*a==v.numerator and b*b==v.denominator:return F(a,b)
   self.near=True;return F(math.sqrt(v))
  raise ValueError()
_WORDS=[(r'\b(?:the )?square root of\b|\b(?:die )?(?:quadrat)?wurzel (?:aus|von)\b|√',' sqrt '),(r'\b(?:to the power of|raised to|hoch)\b|\*\*',' ^ '),(r'\bsquared\b|\bzum quadrat\b|²',' ^ 2 '),(r'\bcubed\b|³',' ^ 3 '),
 (r'\b(?:multiplied by|multipliziert mit|times|mal)\b|[×·✕]',' * '),(r'\b(?:divided by|geteilt durch|dividiert durch|durch|over)\b|÷',' / '),(r'\bplus\b',' + '),(r'\bminus\b|[−–]',' - '),(r'\b(?:percent|per cent|prozent)\b',' % '),(r'(?<=%)\s*(?:of|von|vom)\b(?: the)?',' of '),(r'(?<=%)\s*off\b(?: of)?',' off '),
 (r'(?<=[\d)])\s*x\s*(?=[\d($€£-])',' * ')]
_LEAD=r"(?:(?:hey|hi|hello|hallo|ok(?:ay)?|so|please|bitte|and|und|quick question)[ ,:]+)*"
_ASK=re.compile(_LEAD+r"(?:(?P<sure>calculate|compute|evaluate|work out|run python|how much (?:is|are|does)|(?:be)?rechne(?: mir)?(?: bitte)?(?: mal)?(?: aus)?|wie ?viel(?:e)? (?:ist|sind|ergibt|ergeben|macht|machen|gibt|wäre))|what(?:['’]?s| is| are| does| do)?|can you (?:calculate|work out)|(?:was|wieviel) (?:ist|sind|ergibt|ergeben|macht|gibt))?[ :]*(?:the (?:result|answer|value|sum) of )?(?P<sum>.+)",re.I|re.S)
_END=re.compile(r"(?:\s*(?:[?!.]|\bplease\b|\bbitte\b|\bfor me\b|\bfür mich\b|\bin total\b|\bzusammen\b|\binsgesamt\b|\baus\b|\bequals?\b|\bmake\b|\bergibt\b|\bgleich\b))+\s*$",re.I)
def sum_(text):
 """The answer to a message that is only a sum, or None."""
 t=' '.join(str(text).split());equal=bool(re.search(r'=\s*\??$|\bequals?\W*$|\bgleich\W*$',t,re.I))
 t=_END.sub('',re.sub(r'\s*=\s*\??\s*$','',t));m=_ASK.fullmatch(t)
 if not m or len(t)>300:return None
 raw=m['sum'].strip();sure=bool(m['sure']) or equal;de=german(t) or not re.search('[a-z]{2}',t,re.I) and bool(re.search(r'\d,\d{1,2}(?!\d)|\d\.\d{3},\d',t)) and not re.search(r'\d\.\d(?!\d\d(?!\d))|\d,\d{3}(?!\d)',t);command=bool(re.match(r'\W*(?:calculate|evaluate|compute|run python)\b',t,re.I))
 if not sure and (re.fullmatch(r'\+?[\d.()]+(?:[-/x×][\d.()]+)*',raw,re.I) or raw[:1]=='+'):return None   # a day, a size, a phone number
 money={_CURRENCY[w.lower()] for w in re.findall(r'[$€£]|\b(?:dollars?|bucks|euros?)\b',raw,re.I)};s=re.sub(r'[$€£]|\b(?:dollars?|bucks|euros?)\b',' ',raw,flags=re.I)
 for a,b in _WORDS:s=re.sub(a,b,s,flags=re.I)
 if de:s=re.sub(r'(?<=\d) : (?=\d)',' / ',s)
 tokens=[];s=s.strip();i=0;literals=[]
 while i<len(s):
  if s[i].isspace():i+=1;continue
  if n:=re.compile(_NUM).match(s,i):
   v=number(n[0],de)
   if v is None or tokens and (isinstance(tokens[-1],F) or tokens[-1] in (')','%')):return None
   tokens.append(v);literals.append(n[0]);i=n.end();continue
  w=re.compile(r'sqrt|off|of|[-+*/^()%]',re.I).match(s,i)
  if not w or w[0]=='(' and tokens and (isinstance(tokens[-1],F) or tokens[-1] in (')','%')) or w[0]=='sqrt' and tokens and isinstance(tokens[-1],F):return None
  tokens.append(w[0].lower());i=w.end()
 if len(money)>1 or not any(not isinstance(x,F) and x not in '()' for x in tokens[1:] or ()) and 'sqrt' not in tokens or len(tokens)<2:return None
 if all(isinstance(x,F) or x=='%' for x in tokens):return None
 work=_Sum(tokens)
 try:v=work.all()
 except Zero:return 'Durch null kann man nicht teilen.' if de else 'Nothing can be divided by zero.'
 except (ValueError,OverflowError,RecursionError):return None
 cents=any(re.search(r'[.,]\d\d$',x) for x in literals)
 if money:out,exact=shown(v,de,2,2);sign=money.pop();out=out+' '+sign if de or sign=='€' and not de and '€' in raw and not re.search(r'€\s*\d',raw) else ('-' if out[0]=='-' else '')+sign+out.lstrip('-')
 else:
  out,exact=shown(v,de,6 if v.denominator!=1 and shown(v,de)[1] is False else 10)
  if cents and exact and v.denominator!=1 and (v*100).denominator==1:out=shown(v,de,2,2)[0]
  if not exact and abs(v)<F(1,1000):return None
 exact=exact and not work.near
 if command:return out
 of=dict(zip('+-*/^',(' + ',' - ',' × ',' / ','^')));says='';last=None
 for x in tokens:
  says+=(shown(x,de)[0] if isinstance(x,F) else {'of':' von ' if de else ' of ','off':' off ','sqrt':'√','%':'%'}.get(x) or ('-' if x=='-' and (last is None or last in ('(','*','/','+','-','^','of')) else of.get(x,x)));last=x if not isinstance(x,F) else 0
 part='' if exact or work.near or v.denominator>1000 or tokens.count('/')<2 else ' = %d/%d'%(v.numerator,v.denominator)
 return '%s%s %s %s'%(says.strip(),part,'=' if exact else '≈',out)


# ---- units. Each kind has one unit in which all others are given exactly
def _table():
 K={}
 def add(kind,*rows):
  for names,size in rows:
   each,deep=[''],0
   for c in names:
    deep+=(c=='(')-(c==')')
    if c=='|' and not deep:each.append('')
    else:each[-1]+=c
   for n in each:K[n]=(kind,F(size),each[0])
 add('length',('mm|millimet(?:er|re)s?|millimetern','1/1000'),('cm|centimet(?:er|re)s?|zentimetern?','1/100'),('dm|decimet(?:er|re)s?|dezimetern?','1/10'),('m|met(?:er|re)s?|metern','1'),('km|kilomet(?:er|re)s?|kilometern','1000'),('in|inch(?:es)?|zoll|["”″]','0.0254'),("ft|foot|feet|fu(?:ß|ss)|['’′]",'0.3048'),('yd|yards?','0.9144'),('mi|miles?|meilen?','1609.344'),('nautical miles?|nmi|seemeilen?','1852'))
 add('mass',('mg|milligram(?:s|m)?','1/1000'),('g|gr|grams?|gramm','1'),('kg|kilo(?:gram(?:s|m)?|s)?','1000'),('metric tons?|tonnes?|tonnen','1000000'),('tons?|short tons?','907184.74'),('oz|ounces?|unzen?','28.349523125'),('lbs?|pounds?','453.59237'),('pfund','500'),('stones?|st','6350.29318'),('zentner','50000'))
 add('volume',('ml|millilit(?:er|re)s?|millilitern','1'),('cl|centilit(?:er|re)s?|zentilitern?','10'),('dl|decilit(?:er|re)s?|dezilitern?','100'),('l|lit(?:er|re)s?|litern','1000'),('m³|m3|cubic met(?:er|re)s?|kubikmetern?','1000000'),('cm³|cm3|ccm|cubic centimet(?:er|re)s?|kubikzentimetern?','1'),
  ('teaspoons?|tsp','4.92892159375'),('tablespoons?|tbsp','14.78676478125'),('fl\\.? ?oz|fluid ounces?','29.5735295625'),('cups?','236.5882365'),('pints?','473.176473'),('quarts?','946.352946'),('(?:us )?gallons?|gallonen?','3785.411784'),('(?:imperial|uk|british) gallons?','4546.09'),('(?:imperial|uk|british) pints?','568.26125'))
 add('area',('m²|m2|qm|sqm|square met(?:er|re)s?|quadratmetern?','1'),('cm²|cm2|square centimet(?:er|re)s?|quadratzentimetern?','1/10000'),('km²|km2|square kilomet(?:er|re)s?|quadratkilometern?','1000000'),('ha|hectares?|hektar','10000'),('acres?','4046.8564224'),('ft²|ft2|sq\\.? ?ft|square (?:feet|foot)|quadratfu(?:ß|ss)','0.09290304'),('square miles?|sq\\.? ?mi|quadratmeilen?','2589988.110336'),('square yards?|sq\\.? ?yd','0.83612736'),('square inch(?:es)?|sq\\.? ?in','0.00064516'))
 add('speed',('km/h|kmh|kph|kilomet(?:er|re)s? per hour|kilometern? pro stunde|stundenkilometern?','1000/3600'),('mph|miles per hour|meilen pro stunde','0.44704'),('m/s|met(?:er|re)s? per second|metern? pro sekunde','1'),('knots?|kn|knoten','1852/3600'))
 add('time',('ms|milliseconds?|millisekunden?','1/1000'),('s|sec|secs|seconds?|sekunden?','1'),('min|mins|minutes?|minuten?','60'),('h|hrs?|hours?|stunden?','3600'),('days?|tage?n?','86400'),('weeks?|wochen?','604800'))
 add('temperature',('°? ?c|(?:°|degrees? |grad )?celsius|degrees? c|grad c','1'),('°? ?f|(?:°|degrees? |grad )?fahrenheit|degrees? f|grad f','2'),('kelvin','3'))
 add('data',('bytes?','1'),('kb|kilobytes?','1000'),('mb|megabytes?','1000000'),('gb|gigabytes?','1000000000'),('tb|terabytes?','1000000000000'))
 add('energy',('kj|kilojoules?','1'),('kcal|kilocalories?|(?:kilo)?kalorien','4.184'),('kwh|kilowatt[ -]?hours?|kilowattstunden?','3600'))
 add('power',('kw|kilowatts?','1000'),('hp|horsepower','745.69987158227022'),('ps|pferdestärken?','735.49875'))
 add('pressure',('bar','100000'),('psi','6894.757293168'),('kpa|kilopascals?','1000'),('hpa|hektopascal','100'))
 add('use',('mpg|miles per gallon|meilen pro gallone','-1'),('l ?/ ?100 ?km|lit(?:er|re)s? (?:per|pro|auf) (?:100|hundred|hundert) ?(?:km|kilomet(?:er|re)s?|kilometern?)','1'))
 return K
_UNITS={k:v for k,v in sorted(_table().items(),key=lambda x:-len(x[0]))}
_U=r"(?:(?:"+'|'.join(r'(?:%s)'%k for k in _UNITS)+r")(?:(?<=['’′\"”″])|(?![\w²³/])))"
_FRAC={'½':'1/2','¼':'1/4','¾':'3/4'}
_Q1=r"(?:-?%s(?: \d/\d{1,2}(?=[ -]))?|\d/\d{1,2}|an?|one|eine[rmns]?|ein)"%_NUM
_Q=r"(?P<q>%s[ -]?%s(?:(?:,? and|,? und|,)? ?%s ?%s)*(?: ?\d{1,2}(?=\s))?)"%(_Q1,_U,_NUM,_U)
_T=r'(?P<t>%s)'%_U
_HOW=[_LEAD+p for p in (
 r"how (?:many|much) (?:degrees? )?%s (?:(?:are|is|do|does|equals?|make|go into)(?: (?:there|it))? ?)?(?:in |into |to )?%s(?: have| has| equal| make| contain)?"%(_T,_Q),
 r"(?:(?:what(?:['’]?s| is| are)|how much (?:is|are)|(?:please )?(?:convert|change|turn)|can you convert) )?%s (?:in|to|into|as|equals how many|is how many|are how many|=) (?:degrees? )?%s"%(_Q,_T),
 r"wie ?viele? (?:grad )?%s (?:(?:sind|ist|hat|haben|entsprechen|entspricht|ergeben|ergibt|gibt es|passen|gehen) ?)?(?:in |auf )?%s"%(_T,_Q),
 r"(?:(?:was|wie ?viele?) (?:ist|sind|wären) |(?:rechne|wandle)(?: mir)?(?: bitte)? )?%s (?:in|nach|zu|auf) (?:grad )?%s(?: um)?"%(_Q,_T))]
def _unit(word):
 w=word.strip().lower();return next(((k,*v) for k,v in _UNITS.items() if re.fullmatch(k,w,re.I)),None)
def convert(text):
 """The answer to a message that only wants a quantity in another unit, or None."""
 t=' '.join(str(text).split())
 for a,b in _FRAC.items():t=re.sub(r'(?<=\d)%s'%a,' '+b,t).replace(a,b)
 t=_END.sub('',re.sub(r'\s*=\s*\??\s*$','',t))
 if len(t)>=160 or not re.search(r'\d|\b(?:an?|one|eine?[rmns]?)\b',t,re.I) or not re.match(_LEAD+r'(?:how (?:many|much)|wie ?viel|what|was|(?:please |can you )?(?:convert|change|turn)|rechne|wandle|an? |one |eine? |-?\d)',t,re.I):return None   # the patterns below are long, so most messages never build them
 m=next((m for p in _HOW if (m:=re.fullmatch(p,t,re.I))),None)
 if not m:return None
 de=german(t);want=_unit(m['t']);parts=[]
 for n,u in re.findall(r'(%s)[ -]?(%s)'%(_Q1,_U),m['q'],re.I):
  whole,_,part=n.lower().partition(' ')
  if '/' in whole:whole,part='0',whole
  v=F(1) if re.match('[aeo]',whole) else number(whole.lstrip('-'),de)
  if v is None or part and part.endswith('/0'):return None
  parts.append(((-1 if whole[:1]=='-' else 1)*(v+(F(part) if part else 0)),_unit(u),u))
 loose=re.search(r"(?:['’′]|\bft\b|\bfeet\b|\bfoot\b) ?(\d{1,2})$",m['q'])   # 5'11 without a sign for the inches
 if loose:parts.append((F(loose[1]),_unit('in'),'in'))
 if not want or not parts or any(p[1] is None for p in parts):return None
 if want[1]=='volume' and all(p[1][3]=='oz' for p in parts):parts=[(v,_unit('fl oz'),u) for v,_,u in parts]
 if want[3]=='oz' and parts[0][1][1]=='volume':want=_unit('fl oz')
 kind=want[1]
 if any(p[1][1]!=kind for p in parts) or all(p[1][3]==want[3] for p in parts) or len(parts)>1 and (kind in ('temperature','use') or any(parts[i][1][2]<=parts[i+1][1][2] for i in range(len(parts)-1))):return None
 v,u=parts[0][0],parts[0][1]
 if kind=='temperature':
  k={1:v+F('273.15'),2:(v-32)*F(5,9)+F('273.15'),3:v}[int(u[2])]
  if k<0:return 'So kalt kann nichts sein.' if de else 'Nothing can be that cold.'
  out={1:k-F('273.15'),2:(k-F('273.15'))*F(9,5)+32,3:k}[int(want[2])]
 elif any(p[0]<0 for p in parts):return None
 elif kind=='use':
  if v<=0:return None
  out=100*F('3.785411784')/F('1.609344')/v
 else:out=sum(p[0]*p[1][2] for p in parts)/want[2]
 text_,exact=shown(out,de,4)
 if not exact:
  places=2 if abs(out)>=1000 else 3
  if abs(out)<1:
   if not out or abs(out)<F(1,10**9):return None
   places=3
   while abs(out)*10**places<1000:places+=1
  text_=shown(out,de,places)[0]
 names={x[3] for _,x,_ in parts}|{want[3]};says=re.sub(_NUM+r'(?!/)(?<!/)',lambda n:shown(number(n[0],de) or 0,de)[0] if '/' not in m['q'] else n[0],m['q']).strip()
 us=names&{'teaspoons?','fl\\.? ?oz','cups?','pints?','quarts?','(?:us )?gallons?','mpg'};why=''
 if us:why=' (US-Maße)' if de else ' (US measures)'
 elif 'tons?' in names:why=' (US-Tonne zu 2.000 Pfund)' if de else ' (US ton of 2,000 pounds)'
 elif 'pfund' in names:why=' (1 Pfund = 500 g)'
 elif kind=='data':why=' (1 GB = 1.000 MB)' if de else ' (1 GB = 1,000 MB)'
 return '%s %s %s %s%s'%(says,'=' if exact else '≈',text_,m['t'].strip(),why)


# ---- the date and the time, from the clock of this computer
_DAYS=('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday');_TAGE=('Montag','Dienstag','Mittwoch','Donnerstag','Freitag','Samstag','Sonntag')
_MONTHS=('January','February','March','April','May','June','July','August','September','October','November','December');_MONATE=('Januar','Februar','März','April','Mai','Juni','Juli','August','September','Oktober','November','Dezember')
_POLITE=r"(?:(?:hey|hi|hello|hallo|ok(?:ay)?|please|bitte|denbox|(?:can|could) you (?:please )?tell me|do you know|tell me|weißt du|kannst du mir sagen|sag mir(?: bitte| mal)?)[ ,:]+)*"
_NOWS=r"(?: (?:today|now|right now|currently|at the moment|again|exactly|please))*"
_JETZT=r"(?: (?:heute|jetzt|gerade|eigentlich|denn|genau|bitte|noch mal|nochmal))*"
_DAY=re.compile(_POLITE+r"(?:what(?:['’]?s| is| was)? (?:the )?(?:exact |current |today['’]s |full )*(?:day|date|weekday)(?: and (?:day|date))?(?: of the week)?(?: (?:is it|it is|is|do we have|are we))?(?P<a> (?:today|tomorrow|yesterday))?|what(?:['’]?s| is) (?:today|tomorrow)['’]?s? (?:date|day)|what is today|what(?: day| date)? (?:is|was|will be) (?:it )?(?:yesterday|tomorrow)|which (?:day|date) is (?:it|today)|what day(?: is)? today is)"+_NOWS+r"\W*",re.I)
_TAG=re.compile(_POLITE+r"(?:welche[rsn]? (?:wochen)?(?:tag|datum) (?:ist|haben wir|war|es ist|wir haben)|was (?:ist|haben wir|war)(?P<a> (?:heute|morgen|gestern)) für (?:ein(?:en)? )?(?:wochen)?(?:tag|datum)|was für (?:ein(?:en)? |ein )?(?:wochen)?(?:tag|datum) (?:ist|haben wir|war)|(?:der|den) wievielte[nr]? (?:ist|haben wir)|wie (?:ist|lautet) (?:das|unser) (?:heutige |aktuelle )?datum|(?:das )?(?:heutige |aktuelle )?datum|welches datum)(?P<b> (?:heute|morgen|gestern))?"+_JETZT+r"\W*",re.I)
_TIME=re.compile(_POLITE+r"(?:what(?:['’]?s| is)? (?:the )?(?:exact |current )?time(?: is it| it is| do we have)?|what time(?: is)? it(?: is)?|got the time|the time)"+_NOWS+r"\W*",re.I)
_UHR=re.compile(_POLITE+r"(?:wie ?viel uhr (?:ist es|haben wir|es ist)|wie spät(?: (?:ist|es ist))?(?: es| ist es| haben wir)?|(?:die )?(?:aktuelle )?uhrzeit)"+_JETZT+r"\W*",re.I)
_YEAR=re.compile(_POLITE+r"(?:(?P<en>(?:what|which) (?P<x>year|month) (?:is it|are we in|do we have|is this|it is))"+_NOWS+r"|(?:welche[ns]? (?P<y>jahr|monat) (?:haben wir|ist))"+_JETZT+r")\W*",re.I)
_DATE=r"(?:(?P<m1>%s)\.? (?P<d1>\d{1,2})(?:st|nd|rd|th)?(?:,? (?P<y1>\d{4}))?|(?P<d2>\d{1,2})(?:\.|st|nd|rd|th)? (?:of )?(?P<m2>%s)\.?(?:,? (?P<y2>\d{4}))?|(?P<y3>\d{4})-(?P<m3>\d\d)-(?P<d3>\d\d)|(?P<d4>\d{1,2})\.(?P<m4>\d{1,2})\.(?P<y4>\d{4})|(?P<feast>christmas(?: day| eve)?|new year(?:['’]?s)?(?: day| eve)?|weihnachten|heiligabend|silvester|neujahr|halloween))"%(('|'.join(m[:3]+'(?:'+m[3:]+')?' for m in _MONTHS+('März','Mai','Oktober','Dezember'))+'|januar|februar|juni|juli',)*2)
_WEEKDAY=re.compile(_POLITE+r"(?:what|which|on what|on which) (?:day(?: of the week)?|weekday) (?:is|was|will|does|did)(?: be)? (?:the )?%s(?: be| fall on| on)?\W*"%_DATE,re.I)
_WOCHENTAG=re.compile(_POLITE+r"(?:welcher|auf welchen|an welchem|was für ein) (?:wochen)?tag (?:ist|war|fällt|wird) (?:der |am )?%s\W*"%_DATE,re.I)
_UNTIL=re.compile(_POLITE+r"(?:how many days (?:are (?:there |left )?|is it |left )?(?:until|till|to|before)|how long (?:is it )?(?:until|till)|wie ?viele tage (?:sind es |noch |bleiben |dauert es )*bis(?: zum| zu)?) (?:the )?%s\W*"%_DATE,re.I)
def _day(m,now,ahead=False):
 g=m.groupdict()
 if f:=(g['feast'] or '').lower():
  month,day=(10,31) if f=='halloween' else (12,24) if 'eve' in f and 'christmas' in f or f=='heiligabend' else (12,31) if 'eve' in f or f=='silvester' else (1,1) if 'new' in f or f=='neujahr' else (12,25) if 'christ' in f else (12,24);year=None
 else:
  n=next(i for i in '1234' if g['d'+i]);word=g['m'+n];day=int(g['d'+n]);year=g['y'+n] and int(g['y'+n])
  month=int(word) if word.isdigit() else next(i for i,(a,b) in enumerate(zip(_MONTHS,_MONATE),1) if word.lower()[:3] in (a[:3].lower(),b[:3].lower()))
 try:
  d=datetime.date(year or now.year,month,day)
  return d if year or not ahead or d>=now.date() else datetime.date(now.year+1,month,day)
 except ValueError:return None
def clock(text,now=None):
 """The answer to a message that only asks for the day, the time, the weekday of a date or the days until one, or None."""
 now=now or datetime.datetime.now();t=' '.join(str(text).split())
 if len(t)>120:return None
 en=lambda d:'%s, %s %d, %d'%(_DAYS[d.weekday()],_MONTHS[d.month-1],d.day,d.year);de=lambda d:'%s, der %d. %s %d'%(_TAGE[d.weekday()],d.day,_MONATE[d.month-1],d.year)
 for p,says in ((_DAY,en),(_TAG,de)):
  if m:=p.fullmatch(t):
   a=' '.join(str(v or '') for v in m.groupdict().values()).lower();a=a if a.strip() else t.lower();off=1 if re.search('tomorrow|morgen',a) else -1 if re.search('yesterday|gestern',a) else 0;d=(now+datetime.timedelta(days=off)).date()
   return ('%s is %s.'%({0:'Today',1:'Tomorrow',-1:'Yesterday'}[off],says(d))).replace('Yesterday is','Yesterday was') if p is _DAY else ('%s ist %s.'%({0:'Heute',1:'Morgen',-1:'Gestern'}[off],says(d))).replace('Gestern ist','Gestern war')
 if _TIME.fullmatch(t):return 'It is %d:%02d %s, by the clock of this computer.'%(now.hour%12 or 12,now.minute,'am' if now.hour<12 else 'pm')
 if _UHR.fullmatch(t):return 'Es ist %d:%02d Uhr, nach der Uhr dieses Computers.'%(now.hour,now.minute)
 if m:=_YEAR.fullmatch(t):
  if m['en']:return 'It is %s.'%(now.year if m['x'].lower()=='year' else '%s %d'%(_MONTHS[now.month-1],now.year))
  return 'Wir haben %s.'%('das Jahr %d'%now.year if m['y'].lower()=='jahr' else '%s %d'%(_MONATE[now.month-1],now.year))
 if (m:=_WEEKDAY.fullmatch(t) or _WOCHENTAG.fullmatch(t)) and (d:=_day(m,now,not re.search(r'\b(?:was|did|war)\b',t,re.I))):
  if m.re is _WEEKDAY:return '%s %d, %d %s a %s.'%(_MONTHS[d.month-1],d.day,d.year,'was' if d<now.date() else 'is',_DAYS[d.weekday()])
  return 'Der %d. %s %d %s ein %s.'%(d.day,_MONATE[d.month-1],d.year,'war' if d<now.date() else 'ist',_TAGE[d.weekday()])
 if (m:=_UNTIL.fullmatch(t)) and (d:=_day(m,now,True)):
  n=(d-now.date()).days;g=german(t)
  if n<0:return None
  return ('Es %s %d %s bis %s.'%('ist' if n==1 else 'sind',n,'Tag' if n==1 else 'Tage',de(d).replace(', der',', dem')) if g else 'It is %d %s until %s.'%(n,'day' if n==1 else 'days',en(d))) if n else ('Das ist heute.' if g else 'That is today.')
def said(text,now=None):
 """The answer to a message that is only a sum, a conversion or a question for the date, or None: then it is not for the calculator."""
 if not isinstance(text,str) or len(text)>300 or '\n' in text.strip():return None
 for f in (lambda t:clock(t,now),convert,sum_):
  try:
   if (v:=f(text)) is not None:return v
  except (ValueError,ArithmeticError,LookupError,RecursionError):pass
