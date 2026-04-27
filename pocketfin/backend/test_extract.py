import sys, json
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()

from agents.extractor import classify_doc_type, extract_financial_fields

sample = """
SUNRISE BAKERY
Income Statement
For the Year Ended December 31, 2024

Revenue:
  Bread Sales         $185,000
  Pastry Sales         $92,000
  Catering Services    $43,000
Total Revenue                      $320,000

Cost of Goods Sold                 $128,000
Gross Profit                       $192,000

Operating Expenses:
  Rent                 $36,000
  Salaries            $84,000
  Utilities             $9,600
  Supplies              $7,200
Total Operating Expenses           $136,800

Operating Income                    $55,200
Interest Expense                     $4,800
Income Before Tax                   $50,400
Income Tax Expense                  $10,080
Net Income                          $40,320
"""

try:
    doc_type = classify_doc_type(sample)
    print("Doc type:", doc_type)
    result = extract_financial_fields(sample, doc_type, "sunrise_bakery_income_statement.pdf")
    print(json.dumps(result, indent=2))
except Exception as e:
    print("ERROR:", e)
    import traceback; traceback.print_exc()
