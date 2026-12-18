"""V5 numerical assessment, before CAD creation. Screens retain stated limits."""
import json,math
from pathlib import Path
P=Path(__file__).resolve().parent
parts=json.loads((P/'assessment-parts.json').read_text())
floor=json.loads((P/'single-side-assessment.json').read_text())
assert len(parts)==47 and floor['SMT_bottom']==0 and floor['SMT_top']==45
power=3.432*.65/.85
r_on=.14;vin=4.75
current=(vin-math.sqrt(vin*vin-4*r_on*power))/(2*r_on)
ilim_min=25230/(32.4*1.01)**1.016/1000
ilim_max=22980/(32.4*.99)**.94/1000
assert current<ilim_min and ilim_max<1
# All shunt returns are included, including amplifier/comparator/regulator and RX LED.
# Catalog shunt 0.1%,25ppm/K; add 5mohm for shared land/trace resistance in the sensitivity bound.
rs_min=1.2*(1-.001-25e-6*40)-.005
rs_max=1.2*(1+.001+25e-6*40)+.005
gmin=25*(1-.002-7e-6*40);gmax=25*(1+.002+7e-6*40)
vos=(15+80e-3*40+5*(4.3-1.8)+12/10**(132/20)*1e6)*1e-6
rise=[(.396/gmax-vos)/rs_max*1e3,(.404/gmin+vos)/rs_min*1e3]
fall=[(.387/gmax-vos)/rs_max*1e3,(.400/gmin+vos)/rs_min*1e3]
assert min(rise+fall)>11.5 and max(rise+fall)<14.5
vl=(.0115*rs_max+vos)*gmax
vh=(.0145*rs_min-vos)*gmin
assert vl<.387 and vh>.404
collector=(.005-1/(330*.99))*25/26
side_min=65e-6+13e-6+1.27/(10e3*.99)+100e-6
assert collector>side_min
out={'status':'assessment_complete_for_declared_single_USB_supply_and_top_SMT; hardware_validation_pending','power':{'single_USB_input':True,'regulated_VBUS_target_V':[4.75,5.25],'specified_supply_min_A':1,'3V3_capacity_budget_A':.65,'3V3_screen_V':[3.1845,3.432],'input_current_at4_75V_Ron140mohm_eff85_A':current,'TPS2553_Rlim_ohm':32400,'limit_min_A':ilim_min,'limit_max_A':ilim_max,'buck_input_min_screen_V':vin-current*r_on,'switch_loss_W':current**2*r_on,'direct_input_cap_nominal_uF':1,'direct_input_cap_plus10pct_uF':1.1,'original_direct_cap_nominal_uF':57,'general_USB2_100mA_before_enum_and500mA_after_supported_at_full_load':False,'short_transient_peak_is_bounded_by_DC_Ilim_max':False,'reverse_protection':'TPS2553 built-in reverse voltage cutoff; no second source or 24V stage','supervisor':'TLV803EA29DBZR open drain,2.93V nominal;130..270ms release delay;RESET button may ground EN without shorting push-pull output','undervoltage_monitor_is_3V0_operation_guarantee':False},'OT_receiver':{'architecture':'all-current 1.2ohm shunt+INA190A1 gain25+TLV6700 fixed thresholds+TLP2361 logic isolation','Rshunt_ohm':1.2,'Rshunt_tolerance':.001,'Rshunt_TCR_ppm_K':25,'extra_land_trace_allowance_ohm':.005,'shunt_range_ohm':[rs_min,rs_max],'gain_range':[gmin,gmax],'offset_allowance_uV':vos*1e6,'rising_threshold_mA':rise,'falling_threshold_mA':fall,'output_at11_5mA_upper_V':vl,'output_at14_5mA_lower_V':vh,'comparator_falling_min_V':.387,'comparator_rising_max_V':.404,'protocol_11_5_14_5mA_screen_pass':True,'shunt_drop_at23mA_upper_V':.023*rs_max,'GPIO35_high_means':'LOW bus current; inverted relative to V4','collector_available_at5mA_VBE1_beta25_A':collector,'side_quiescent_and_min_regulation_A':side_min,'side_supply_margin_A':collector-side_min,'old_AMC23C12_reused':False,'reference_regulator':'TLVH431A 23.2k/10k,nominal4.1168V;22uF single output cap for phase-margin region per datasheet Fig5-15..17,not a general capacitor array','dynamic_proof':'INA190 bandwidth and TLV6700 delays support 1kbit/s design; measured full chain and 0/25/65C sweep still required','TX':'retains LTV-817 and BCP53; R4 330->150ohm improves LED drive; voltage/edge corners based on curves and require sample tests'},'placement':{k:v for k,v in floor.items() if k!='locations'},'production_release':False}
(P/'assessment-results.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'power':out['power'],'receiver_rise_mA':rise,'receiver_fall_mA':fall,'supply_margin_mA':(collector-side_min)*1e3},indent=2))
