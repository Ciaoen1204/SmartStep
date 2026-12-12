import sys,types,csv
class ADC:
    ATTN_11DB=0
    def __init__(self,*a,**kw):self.x=0
    def read_u16(self):return self.x
sys.modules['machine']=types.SimpleNamespace(ADC=ADC,Pin=int)
from esp32.sensor import Sensor
zones='ABCD'
s={z:Sensor(i,12000,8000) for i,z in enumerate(zones)}
rows=[]
for z in zones:
 for i in range(20):
    peak=[16000,24000,32000,40000][i%4]
    events=[]
    for j in range(24):
        for k,v in s.items():
            v.adc.x=peak if k==z and 6<=j<14 else 0
            e=v.read()[3]
            if e!='-':events.append((k,e,j))
    assert [(k,e) for k,e,j in events]==[(z,'PRESS'),(z,'RELEASE')]
    rows.append([z,i+1,peak,events[0][2]-5,events[1][2]-13])
with open('sensor_trials.csv','w',newline='') as f:
 w=csv.writer(f)
 w.writerow(['simulated_zone','trial','peak','press_samples','release_samples'])
 w.writerows(rows)
print(len(rows),rows[:4])
