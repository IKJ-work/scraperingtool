"""
check_number.py — quick legitimacy check on a suspicious/harassing phone number.

Usage:
    python3 check.py
    python3 check.py "03009662279"
    python3 check.py "+923009662279"

What this gives you:
    - Whether the number is validly formatted / real
    - Country, region, possible timezone, and carrier
      (based on numbering plan, not live lookup)
    - Number type (mobile, landline, VOIP, toll-free)
    - A ready link to search public spam-report sites

What this does NOT and CANNOT give you (no legitimate tool can):
    - The owner's name, CNIC, or address
    - Live GPS / real-time location
That data is only accessible to telecom operators and law enforcement
with a legal warrant. Anything claiming otherwise is a scam or illegal
spyware (e.g. SS7 exploitation) — using it can violate PECA 2016 in Pakistan.
"""

import sys
from datetime import datetime
import phonenumbers
from phonenumbers import carrier, geocoder, number_type, timezone, PhoneNumberType

DEFAULT_NUMBER = "03009662279"
REPORT_FILE = "phone_number_report.txt"

TYPE_NAMES = {
    PhoneNumberType.MOBILE: "Mobile",
    PhoneNumberType.FIXED_LINE: "Landline",
    PhoneNumberType.FIXED_LINE_OR_MOBILE: "Mobile or Landline",
    PhoneNumberType.TOLL_FREE: "Toll-free",
    PhoneNumberType.VOIP: "VOIP (internet-based, common for spam)",
    PhoneNumberType.UNKNOWN: "Unknown",
}

def analyze(raw_number: str):
    try:
        default_region = "PK" if raw_number.strip().startswith("0") else None
        num = phonenumbers.parse(raw_number, default_region)
    except phonenumbers.NumberParseException as e:
        return {"error": f"Could not parse number: {e}"}

    valid = phonenumbers.is_valid_number(num)
    country_code = num.country_code
    region_code = phonenumbers.region_code_for_number(num)
    location = geocoder.description_for_number(num, "en")
    carrier_name = carrier.name_for_number(num, "en")
    n_type = TYPE_NAMES.get(number_type(num), "Unknown")
    time_zones = timezone.time_zones_for_number(num)
    intl_format = phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
    national_format = phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.NATIONAL)
    search_number = intl_format.replace(" ", "")

    return {
        "input": raw_number,
        "valid": valid,
        "location": location or "Unknown",
        "country_code": f"+{country_code}",
        "region_code": region_code or "Unknown",
        "time_zone": ", ".join(time_zones) if time_zones else "Unknown",
        "carrier": carrier_name or "Unknown (often true for VOIP/spam numbers)",
        "number_type": n_type,
        "international": intl_format,
        "national": national_format,
        "spam_search": f"https://www.google.com/search?q=\"{search_number}\"+spam+OR+scam",
        "truecaller_search": f"https://www.truecaller.com/search/pk/{search_number.lstrip('+')}",
    }


def build_report(result: dict) -> str:
    if "error" in result:
        return result["error"]

    live_location_note = (
        "Exact real-time location is not available from a phone number using public "
        "or legal APIs. Mobile tower/GPS location data is controlled by telecom "
        "operators and device owners, and requires consent or legal authorization."
    )

    return f"""Phone Number Intelligence Report
Generated at: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

Input number:       {result["input"]}
Valid number:       {result["valid"]}
Location metadata:  {result["location"]}
Country code:       {result["country_code"]}
Region code:        {result["region_code"]}
Time zone:          {result["time_zone"]}
Carrier:            {result["carrier"]}
Number type:        {result["number_type"]}
International:      {result["international"]}
National:           {result["national"]}

Live Location Feasibility
{live_location_note}

Public OSINT Checks
Google spam/scam search:
{result["spam_search"]}

Truecaller lookup:
{result["truecaller_search"]}

Project Conclusion
This tool performs phone number intelligence using public numbering-plan metadata.
It can validate a Pakistani number and identify country, carrier, timezone, and
number type. It does not perform unauthorized live tracking.
"""


def check(raw_number: str):
    result = analyze(raw_number)
    if "error" in result:
        print(result["error"])
        return

    print(f"Valid number:     {result['valid']}")
    print(f"Location:         {result['location']}")
    print(f"Country code:     {result['country_code']}")
    print(f"Region code:      {result['region_code']}")
    print(f"Time zone:        {result['time_zone']}")
    print(f"Carrier:          {result['carrier']}")
    print(f"Number type:      {result['number_type']}")
    print(f"International:    {result['international']}")
    print(f"National:         {result['national']}")

    if result["number_type"] == "Mobile":
        print("\nLocation note:     Mobile numbers show country/carrier only; they do not reveal live GPS, city, or address.")

    if result["number_type"] == "VOIP (internet-based, common for spam)":
        print("\nWarning:          VOIP numbers are commonly used for spam/scam calls since they're cheap and disposable.")

    print(f"\nCheck if others reported this number as spam:")
    print(f"  {result['spam_search']}")
    print(f"  {result['truecaller_search']}")

    with open(REPORT_FILE, "w", encoding="utf-8") as report:
        report.write(build_report(result))
    print(f"\nReport saved:      {REPORT_FILE}")

if __name__ == "__main__":
    if len(sys.argv) > 2:
        print("Usage: python3 check.py \"03328054516\"")
        sys.exit(1)

    check(sys.argv[1] if len(sys.argv) == 2 else DEFAULT_NUMBER)
