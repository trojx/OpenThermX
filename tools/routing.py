"""Top-only placement, 2 copper layers; explicit USB and buck paths then routing."""
import itertools,json,math,subprocess,tempfile
from collections import defaultdict
from layout import HERE,foot,holes,lands,trans
tracks=[];vias=[]
def line(n,z,w,*pts):
 for (x,y),(u,v) in itertools.pairwise(pts):
  if (x,y)!=(u,v):tracks.append((n,z,w,x,y,u,v))
def via(n,x,y,d=.5,h=.25):vias.append((n,x,y,d,h))
for x,y,d,h in foot['U10']['vias']:via('GND',*trans('U10',x,y),d,h)
# Ground stitch at the right module ground land, inside the otherwise isolated top island.
via('GND',29.95,8.05,.45,.20)
USB_Y=23.985
for sign,n,z in [(1,'USB_D+',1),(-1,'USB_D-',0)]:
 def pt(x,y,sign=sign):return x,USB_Y+sign*y
 line(n,z,.17,pt(4.65,-.7),pt(4.65,-.5),pt(5.55,.4),pt(5.55,.7))
 line(n,0,.12,pt(5.55,.7),pt(5.55,.54),pt(5.98,.11),pt(9.0,.11),pt(9.15,.26))
 line(n,0,.37,pt(9.15,.26),pt(10.1,.26))
 line(n,0,.155,pt(10.1,.26),pt(10.475,.635),pt(11.85,.635))
for i in range(2):line('5V_SYS',1,.45,(2.8+i*4.6,USB_Y-.7),(2.8+i*4.6,USB_Y+.7))
line('5V_SYS',0,.12,(2.8,USB_Y-.7),(2.8,USB_Y-1.265),(7.4,USB_Y-1.265),(7.4,USB_Y-.7))
# Connector duplicate contacts are joined before the trunk to the buck.
line('USB_CC2',0,.17,(6.45,USB_Y+.7),(6.45,USB_Y+.865),(5.6,USB_Y+1.715))
# Compact buck loops; SW and VOS leave different physical pins on the right.
line('TPS_SW',0,.20,(19.95,2.35),(20.65,2.35),(20.9,2.1),(21.5,2.1))
line('5V_SYS',0,.20,(16.7,1.6),(17.1,1.6),(17.5,2),(17.5,2.85),(18.05,2.85))
line('5V_SYS',0,.20,(17.5,2.35),(18.05,2.35))
line('3V3_SYS',0,.6,(23.5,2.1),(23.5,3.3),(21,5.3))
# Separate VOS Kelvin pickup at C9 output, outside the switching loop.
line('3V3_SYS',0,.15,(19.95,2.85),(20.5,2.85),(20.5,4.8),(21,5.3))
# The back-side VBUS escape passes the shell before widening into the trunk.
line('5V_SYS',1,.12,(7.4,USB_Y+.7),(7.4,USB_Y+1.265),(8.7,USB_Y+1.265),(8.7,27))
BUS={'OT1','OT2','OT_P','OT_B','OT_C','OT_N','OT_E1','OT_RX_A'}
def autoroute():
 with tempfile.TemporaryDirectory() as td:
  app=td+'/router';subprocess.run(['g++','-std=c++17','-O3',str(HERE/'router.cpp'),'-o',app],check=True)
  buf=[]
  def emit(*args):buf.append(' '.join(map(str,args)))
  ep=defaultdict(list)
  for r,p,n,x,y,w,h,z in lands():
   emit('p',n or 'NC',z,x,y,w,h)
   if n:ep[n].append((r,p,x,y,z))
  ep['USB_CC2'].append(('escape','1',5.6,USB_Y+1.715,0))
  for x,y in holes.values():emit('h',x,y)
  for t in tracks:emit('t',*t)
  for v in vias:emit('v',*v)
  def pad(ref,p):return next((x,y,z) for r,pi,n,x,y,w,h,z in lands() if r==ref and pi==str(p))
  def connect(n,a,b,w=.2):emit('c',n,w,*a,*b)
  priority=['TPS_SW','USB_CC1','USB_CC2','5V_SYS','3V3_SYS']
  for n in priority+[n for n in ep if n not in priority+['GND','OT_N','USB_D+','USB_D-']]:
   terms=[(x,y,z) for r,p,x,y,z in ep[n] if not (r=='U8' and p=='6')]
   if n=='USB_CC2':terms=[(5.6,USB_Y+1.715,0),pad('R13','1')]
   if n=='5V_SYS':terms=[(8.7,27,1),pad('C8','1')]
   if not terms:continue
   done=[terms.pop(0)]
   while terms:
    _,a,b=min((math.dist(a[:2],b[:2]),a,b) for a in done for b in terms)
    w=.4 if n in ['5V_SYS','5V_SYS','3V3_SYS'] else .2
    connect(n,a,b,w);done.append(b);terms.remove(b)
  for n in ['GND','OT_N']:
   for r,p,x,y,z in ep[n]:
    if z==-1 or (r=='U10' and p in ['40','41']):continue
    connect(n,(x,y,z),(0,0,2),.2)
  r=subprocess.run([app],input='\n'.join(buf)+'\n',text=True,capture_output=True,check=True)
  (HERE.parent/'checks/router.log').write_text(r.stderr);print(r.stderr)
  for row in r.stdout.splitlines():
   k,n,*v=row.split()
   if k=='v':via(n,*map(float,v))
   else:tracks.append((n,int(v[0]),*map(float,v[1:])))
  (HERE.parent/'checks/routes.json').write_text(json.dumps({'tracks':tracks,'vias':vias},indent=2)+'\n')
