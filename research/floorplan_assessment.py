"""Pack actual part/land envelopes on the top only. No CAD or routing generated."""
import json,math,random
from pathlib import Path
from shapely.geometry import box,Point
P=Path(__file__).resolve().parent
foot=json.loads((P/'assessment-footprints.json').read_text());parts=json.loads((P/'assessment-parts.json').read_text())
holes=[(4,4),(46,4),(46,31),(4,31)]
def env(ref):
 f=foot[ref];x,y,X,Y=f['body']
 for p in f['pads']:
  x=min(x,p['x']-p['w']/2);X=max(X,p['x']+p['w']/2);y=min(y,p['y']-p['h']/2);Y=max(Y,p['y']+p['h']/2)
 return x,y,X,Y
def shape(ref,xy,a):
 x,y,X,Y=env(ref);pts=[(x,y),(X,y),(X,Y),(x,Y)]
 for _ in range(a%360//90):pts=[(v,-u) for u,v in pts]
 xs,ys=zip(*[(u+xy[0],v+xy[1]) for u,v in pts]);return box(min(xs),min(ys),max(xs),max(ys))
fixed={'U10': (20.6, 16.5, 0), 'U11': (5.1, 23.985, 0), 'CN1': (29.5, 3.65, 0), 'U1': (36.7, 11.5, 0), 'U2': (36.7, 17.7, 180), 'Q1': (37.5, 3.8, 90), 'SW1': (3.5, 10, 90), 'SW2': (3.05, 15.3, 180), 'C7': (9.75, 10.55, 270), 'C6': (7.05, 10.4, 0), 'R11': (7.9, 13.4, 0), 'C5': (7.9, 15.4, 180), 'R4': (32.05, 8.175, 180), 'U8': (19, 1.6, 90), 'L2': (22.5, 2.1, 0), 'C8': (18.5, 4.875, 270), 'C9': (22.5, 5, 0), 'U13': (43.5, 21, 180), 'C11': (47.25, 21, 0), 'U14': (43.5, 25, 0), 'C12': (47.5, 25, 90), 'U15': (39.25, 26.5, 0), 'R17': (38, 23.7, 0), 'R18': (38, 29, 0), 'C14': (40.25, 32.5, 0), 'R3': (45.5, 16.9, 0), 'R2': (42.3, 18, 90), 'R1': (38.5, 8.15, 0), 'ZD2': (37.8, 21.5, 0), 'ZD3': (46.5, 18.8, 0), 'D1': (45.2, 9.5, 90), 'D2': (47.550000000000004, 9.5, 90), 'D3': (45.2, 13.5, 90), 'D4': (47.550000000000004, 13.5, 90), 'LED1': (13, 32, 0), 'R14': (16.5, 32, 180), 'LED2': (20, 32, 0), 'R15': (23.5, 32, 180), 'LED3': (27, 32, 0), 'R16': (30.5, 32, 180)}
pref={'U9':(10.8,29.25),'U8':(14.2,28.5),'L2':(18.4,28.5),'C8':(12.3,32),'C9':(17.3,32),'R19':(9.1,32),'C10':(9.8,27.2),'U12':(8.6,18),'R12':(5.1,19.75),'R13':(6.2,28.0),'C13':(32.05,21.35),'R1':(40.4,21.05),'R2':(44.5,20),'R3':(45.5,16),'U13':(44.3,18.2),'U14':(45.8,24.2),'U15':(47,17.2),'C11':(44.5,16.8),'C12':(48.1,25.4),'C14':(47.4,22.9),'R17':(47,20),'R18':(44.5,22.8),'ZD2':(44.6,25.5),'ZD3':(46.5,6.8)}
logic={'U9','U8','L2','C8','C9','R19','C10','U12','R12','R13','C13'}
board=box(.25,.25,49.75,34.75)
def valid(r,g,objects):
 if not board.contains(g):return False
 if r!='U10' and g.intersects(box(9,2.5,17,8.5)):return False
 if min(g.distance(Point(h)) for h in holes)<3.2:return False
 if r not in fixed:
  if r in logic and g.bounds[2]>34.7:return False
  if r not in logic and g.bounds[0]<36.1:return False
 if any(g.distance(v)<.3-1e-6 for v in objects.values()):return False
 return True

def pack(seed):
 loc={};objects={}
 for r,(x,y,a) in fixed.items():
  g=shape(r,(x,y),a)
  if not valid(r,g,objects):raise ValueError(('fixed',r,g.bounds,[(k,round(g.distance(v),4)) for k,v in objects.items() if g.distance(v)<.3]))
  loc[r]=[x,y,a,0];objects[r]=g
 # Large footprints first; randomize near equal sizes to avoid false failure from one greedy order.
 rng=random.Random(seed)
 order=sorted(set(parts)-set(fixed),key=lambda r:-(shape(r,(0,0),0).area+rng.uniform(-2,2)))
 for r in order:
  px,py=pref[r];candidates=[]
  xlo,xhi=(.5,34.5) if r in logic else (36.5,49)
  for i in range(round(xlo*4),round(xhi*4)+1):
   for j in range(2,138):
    x,y=i/4,j/4
    cost=(x-px)**2+(y-py)**2
    candidates.append((cost,x,y))
  candidates.sort()
  chosen=None
  for _,x,y in candidates:
   for a in [0,90,180,270]:
    g=shape(r,(x,y),a)
    if valid(r,g,objects):chosen=(x,y,a,g);break
   if chosen:break
  if not chosen:return None,r
  x,y,a,g=chosen;loc[r]=[x,y,a,0];objects[r]=g
 return (loc,objects),None

for seed in range(20):
 result,fail=pack(seed)
 if result:break
else:raise ValueError(('No candidate found',fail))
loc,objects=result
pairs=[(objects[a].distance(objects[b]),a,b) for i,a in enumerate(objects) for b in list(objects)[i+1:]]
closest=min(pairs);hole=min((g.distance(Point(h)),r,h) for r,g in objects.items() for h in holes)
res={'status':'actual_47_part_envelopes_fit_top_only_not_routing_proof','seed':seed,'placements':47,'SMT_top':45,'SMT_bottom':0,'THT_top':2,'closest_envelope_gap_mm':closest,'minimum_hole_center_to_envelope_mm':hole,'sum_envelope_area_mm2':sum(g.area for g in objects.values()),'board_mm':[50,35],'copper_layers':2,'new_power_and_OT_circuit_included':True,'routing_proven':False,'RF_access_rectangle_mm':[9,2.5,17,8.5],'locations':loc}
(P/'single-side-assessment.json').write_text(json.dumps(res,ensure_ascii=False,indent=2)+'\n')
svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1 -1 52 37" width="1300" height="925">','<rect x="0" y="0" width="50" height="35" fill="#f8f7ef" stroke="#222" stroke-width=".1"/>']
for x,y in holes:svg.append(f'<circle cx="{x}" cy="{y}" r="3.2" fill="#ddd"/><circle cx="{x}" cy="{y}" r="1.1" fill="white"/>')
for r,g in objects.items():
 x,y,X,Y=g.bounds; color='#e3ad98' if r not in logic and r not in ['U10','U11','SW1','SW2','C5','C6','C7','R11','R4'] and not r.startswith(('LED','R14','R15','R16')) else '#a9cec7'
 svg.append(f'<rect x="{x}" y="{y}" width="{X-x}" height="{Y-y}" fill="{color}" stroke="#333" stroke-width=".06"/><text x="{(x+X)/2}" y="{(y+Y)/2}" font-family="sans-serif" font-size=".65" text-anchor="middle">{r}</text>')
svg.append('</svg>');(P/'single-side-assessment.svg').write_text('\n'.join(svg)+'\n')
print(json.dumps({k:v for k,v in res.items() if k!='locations'},indent=2))
