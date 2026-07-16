import re
import pandas as pd

# Paste your entire log text here (triple quotes)
log_text = """
[15:18:39]  Scrolling for more... (11/25)
[15:18:48]  Found 60 listings total
[15:18:52]    Phone: +92213225616
[15:18:52]    Addr: V2JQ+93 Garden East, Karachi, Pakistan
[15:19:00]    OK: CSS COMEX ACADEMY
[15:19:00]    Web: https://fonts.gstatic.com/
[15:19:00]    Addr: 40/2f, Block 6 P.E.C.H.S., Karachi, 71000, Pakistan
[15:19:04]  [59/100] Unknown
[15:19:08]    OK: 3D Educators - Main Campus
[15:19:08]    Web: https://www.3deducators.com/
...
"""  # ⚠️ Replace with the full log text from your message

lines = log_text.split('\n')
data = []
current = None

for line in lines:
    # Match business name
    ok_match = re.search(r'OK:\s*(.+?)(?:\s*$)', line)
    if ok_match:
        if current:
            data.append(current)
        current = {'Name': ok_match.group(1).strip(), 'Phone': 'N/A', 'Website': 'N/A'}
        continue
    
    if current is None:
        continue
    
    # Match phone
    phone_match = re.search(r'Phone:\s*([+\d\s\-]+)', line)
    if phone_match:
        current['Phone'] = phone_match.group(1).strip()
        continue
    
    # Match website
    web_match = re.search(r'Web:\s*(https?://[^\s]+)', line)
    if web_match:
        current['Website'] = web_match.group(1).strip()
        # continue

# Append last entry
if current:
    data.append(current)

# Create DataFrame and save to Excel
df = pd.DataFrame(data)
df.to_excel('business_leads.xlsx', index=False)
print(f"Saved {len(df)} businesses to business_leads.xlsx")