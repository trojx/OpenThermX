"""Create assessment-only candidate data; generates no schematic or PCB."""
import csv,json
from pathlib import Path
P=Path(__file__).resolve().parent;V4=P.parents[1]/'V4'
rows=list(csv.DictReader((V4/'bom-plan.csv').open()));rows={r['目标位号']:r for r in rows}
parts=json.loads((V4/'tools/parts.json').read_text());foot=json.loads((V4/'tools/footprints.json').read_text())
remove=['CN2','CN3','U7','L1','R6','R7','R8','C1','C2','C4','D5','R5']
for r in remove:rows.pop(r);parts.pop(r);foot.pop(r)
old=rows.pop('ZD1');parts.pop('ZD1');foot.pop('ZD1')
def pad(pin,x,y,w,h,shape='rect',drill=(0,0)):return {'pin':str(pin),'x':x,'y':y,'w':w,'h':h,'shape':shape,'drill':list(drill)}
def fp(w,h,pads):return {'body':[-w/2,-h/2,w/2,h/2],'pads':pads,'vias':[]}
def sot6(width=2.6,padw=1.1,padh=.6,pitch=.95,body=(1.6,2.9)):
 return fp(*body,[pad(i+1,-width/2,(i-1)*pitch,padw,padh) for i in range(3)]+[pad(6-i,width/2,(i-1)*pitch,padw,padh) for i in range(3)])
def setpart(ref,model,code,end,group=None,source='V5必要电气修订',value=None):
 if ref not in rows:
  rows[ref]={k:'' for k in old};rows[ref].update({'目标位号':ref,'功能块':group or 'V5新增','来源位置':source,'数量':'1','装配方式':'SMT','源采购料号':'V5新增'})
 rows[ref].update({'型号或标称值':value or model,'设计采购型号':model,'设计采购编码':code,'目标端点':end,'设计选型状态':'V5评估候选，未生成CAD','选型状态':'有手册依据的功能修订'})
 parts[ref]={'目标位号':ref,'型号':model,'C料号':code,'来源位置':rows[ref]['来源位置'],'目标端点':end,'装配方式':rows[ref]['装配方式'],'封装基准':rows[ref]['封装基准']}
setpart('U9','TPS2553DBVR','C55266','1=USB_VBUS 2=GND 3=USB_VBUS 4=USB_PWR_FAULT 5=USB_ILIM 6=5V_SYS',group='USB电源')
foot['U9']=sot6()
setpart('C10','CL21B105KBFNNNE','C28323','1=USB_VBUS 2=GND',group='USB电源',value='1uF/50V/X7R');foot['C10']=foot['C6']
setpart('R19','0805W8F3242T5E','C36938','1=USB_ILIM 2=GND',group='USB电源',value='32.4k/1%');foot['R19']=foot['R1']
# The exact open-drain supervisor ordering code is finalized after threshold review.
setpart('U12','TLV803EA29DBZR','C1852114','1=GND 2=ESP_EN 3=3V3_SYS',group='复位')
foot['U12']=fp(1.3,2.9,[pad(1,-1.1,-.95,.9,.6),pad(2,-1.1,.95,.9,.6),pad(3,1.1,0,.9,.6)])
setpart('C5','GRM21BR71H104KA01L','C77082','1=3V3_SYS 2=GND',value='100nF/50V/X7R')
# R11 stays as RESET pullup. FAULT uses MCU internal pullup; hardware current limiting is independent.
parts['U10']['目标端点']+=' 4=USB_PWR_FAULT'
setpart('R2','0805W8F8200T5E','C17837','1=OT_C 2=OT_LED_A',value='820ohm/1%')
setpart('R3','RT0805BRD071R2L','C20165807','1=OT_N 2=OT_BR_N',value='1.2ohm/0.1%')
setpart('R4','0805W8F1500T5E','C17471','1=TX_A 2=OT_TX',value='150ohm/1%')
for ref in ['D3','D4']:parts[ref]['目标端点']=parts[ref]['目标端点'].replace('A=OT_N','A=OT_BR_N');rows[ref]['目标端点']=parts[ref]['目标端点']
setpart('U2','TLP2361(TPL,E','C107626','1=OT_LED_A 3=OT_SINK 4=GND 5=OT_RX 6=3V3_SYS')
foot['U2']=fp(3.7,4.55,[pad(1,-3.25,-1.27,1.5,.8),pad(3,-3.25,1.27,1.5,.8),pad(4,3.25,1.27,1.5,.8),pad(5,3.25,0,1.5,.8),pad(6,3.25,-1.27,1.5,.8)])
setpart('U13','INA190A1IDCKR','C2866747','1=OT_N 2=OT_N 3=OT_C 4=OT_N 5=OT_BR_N 6=OT_SENSE',group='OT')
foot['U13']=sot6(2.2,.9,.4,.65,(1.25,2))
setpart('U14','TLV6700DDCR','C2868382','2=OT_N 3=OT_N 4=OT_SENSE 5=OT_C 6=OT_SINK',group='OT')
foot['U14']=sot6(2.7,1.1,.6,.95)
setpart('U15','TLVH431AIDBZR','C398354','1=OT_REF 2=OT_C 3=OT_N',group='OT',source='替代N.U3/ZD1，精密分流稳压')
foot['U15']=fp(1.3,2.9,[pad(1,-1.1,-.95,.9,.6),pad(2,-1.1,.95,.9,.6),pad(3,1.1,0,.9,.6)])
for ref,end in [('C11','1=OT_C 2=OT_N'),('C12','1=OT_C 2=OT_N'),('C13','1=3V3_SYS 2=GND')]:
 setpart(ref,'GRM21BR71H104KA01L','C77082',end,group='OT',value='100nF/50V/X7R');foot[ref]=foot['C7']
setpart('R17','0805W8F2322T5E','C17562','1=OT_C 2=OT_REF',group='OT',value='23.2k/1%');foot['R17']=foot['R1']
setpart('R18','0805W8F1002T5E','C17414','1=OT_REF 2=OT_N',group='OT',value='10k/1%');foot['R18']=foot['R1']
setpart('C14','CL31A226KAHNNNE','C12891','1=OT_C 2=OT_N',group='OT',value='22uF/25V/X5R reference stability');foot['C14']=foot['C9']
for r in parts:
 rows[r]['封装基准']='V5本地封装；原厂尺寸见assessment-footprints.json'
 parts[r]['封装基准']=rows[r]['封装基准']
 rows[r]['目标端点']=parts[r]['目标端点']
assert len(parts)==47 and set(parts)==set(foot)==set(rows)
(P/'assessment-parts.json').write_text(json.dumps(parts,ensure_ascii=False,indent=2)+'\n')
(P/'assessment-footprints.json').write_text(json.dumps(foot,indent=2)+'\n')
(P/'assessment-bom.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')
print('Assessment:',len(parts),'parts',sum(r['装配方式']=='SMT' for r in rows.values()),'SMT')
