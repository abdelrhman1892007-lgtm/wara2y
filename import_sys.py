import sys

sys.stdout.reconfigure(encoding="utf-8")

import re
import io
from pathlib import Path
from datetime import datetime, date
import tkinter as tk
from tkinter import filedialog
import pymupdf
import pytesseract
from PIL import Image, ImageOps




TESSERACT_PATH = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH

OCR_LANG = "ara+eng"
OCR_DPI = 300




TAX_CARD_INDICATORS = {
    "جمهورية مصر العربية": 25,
    "وزارة المالية": 30,
    "مصلحة الضرائب المصرية": 40,
    "مصلحة الضرائب": 35,
}

#
TAX_CARD_MIN_SCORE = 55






START_DATE_REGION = None
END_DATE_REGION = None



def normalize_text(text: str) -> str:
    """
    تنظيف النص وتوحيد بعض الحروف العربية.
    """

    if not text:
        return ""

    
    translation_table = str.maketrans(
        "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
        "01234567890123456789"
    )

    text = text.translate(translation_table)

    
    text = re.sub(r"[\u064B-\u065F\u0670]", "", text)

    
    text = text.replace("أ", "ا")
    text = text.replace("إ", "ا")
    text = text.replace("آ", "ا")
    text = text.replace("ى", "ي")

    
    text = re.sub(r"\s+", " ", text)

    return text.strip()




def extract_digital_pages(pdf_path: str) -> list[str]:
    """
    قراءة النص الموجود داخل PDF لكل صفحة على حدة.
    """

    pages_text = []

    try:
        with pymupdf.open(pdf_path) as doc:

            for page_number, page in enumerate(doc, start=1):

                print(
                    f"Reading digital page {page_number}..."
                )

                page_text = page.get_text("text")

                pages_text.append(page_text)

    except Exception as error:

        print(
            f"[ERROR] Failed to read PDF text: {error}"
        )

    return pages_text




def extract_ocr_pages(pdf_path: str) -> list[str]:
    """
    استخدام OCR على كل صفحة.
    """

    pages_text = []

    try:

        version = pytesseract.get_tesseract_version()

        print(
            f"Tesseract version: {version}"
        )

        with pymupdf.open(pdf_path) as doc:

            for page_number, page in enumerate(
                doc,
                start=1
            ):

                print(
                    f"OCR page {page_number}..."
                )

                pix = page.get_pixmap(
                    dpi=OCR_DPI,
                    alpha=False
                )

                image_bytes = pix.tobytes("png")

                image = Image.open(
                    io.BytesIO(image_bytes)
                )

                # تحسين بسيط للصورة
                image = ImageOps.grayscale(image)
                image = ImageOps.autocontrast(image)

                page_text = pytesseract.image_to_string(
                    image,
                    lang=OCR_LANG,
                    config="--psm 6"
                )

                pages_text.append(page_text)

    except Exception as error:

        print(
            f"[ERROR] OCR failed: {error}"
        )

    return pages_text




def analyze_tax_card_indicators(
    text: str
) -> tuple[int, list[str]]:
    """
    حساب المؤشرات الموجودة داخل الصفحة.
    """

    normalized_text = normalize_text(text)

    score = 0
    matches = []

    for indicator, points in TAX_CARD_INDICATORS.items():

        normalized_indicator = normalize_text(
            indicator
        )

        if normalized_indicator in normalized_text:

            score += points

            matches.append(
                indicator
            )

    return score, matches




def is_tax_card_document(text: str) -> bool:
    """
    تحديد هل الصفحة تبدو بطاقة ضريبية فعلية.

    نحن لا نعتمد على كلمة "بطاقة ضريبية".

    الشرط الأساسي:
        مصلحة الضرائب
        +
        وزارة المالية أو جمهورية مصر العربية
    """

    normalized_text = normalize_text(text)

    has_tax_authority = (
        "مصلحة الضرائب المصرية" in normalized_text
        or "مصلحة الضرائب" in normalized_text
    )

    has_finance_ministry = (
        "وزارة المالية" in normalized_text
    )

    has_egypt = (
        "جمهورية مصر العربية" in normalized_text
    )

    # الحالة الأقوى
    if has_tax_authority and has_finance_ministry:
        return True

    # حالة أخرى مقبولة
    if has_tax_authority and has_egypt:
        return True

    return False




def extract_pages(
    pdf_path: str
) -> tuple[list[str], str]:
    """
    1) نحاول استخراج النص الرقمي.
    2) نفحصه لمعرفة هل يكفي لاكتشاف بطاقة ضريبية.
    3) لو لم يكفِ، نشغل OCR.
    """

    print(
        "\nTrying to read digital PDF text..."
    )

    digital_pages = extract_digital_pages(
        pdf_path
    )

   
    digital_text = "\n".join(
        digital_pages
    )

    if not digital_text.strip():

        print(
            "No digital text found."
        )

    else:

        print(
            f"Digital text length: "
            f"{len(digital_text.strip())}"
        )

    

    for page_text in digital_pages:

        if is_tax_card_document(page_text):

            print(
                "✅ Tax card detected from digital text."
            )

            return digital_pages, "digital"

    
    print(
        "Digital text was not enough to identify "
        "the tax card."
    )

    print(
        "Running OCR..."
    )

    ocr_pages = extract_ocr_pages(
        pdf_path
    )

    return ocr_pages, "ocr"


#

DATE_FORMATS = [
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%d/%m/%y",
    "%d-%m-%y",
    "%Y/%m/%d",
    "%Y-%m-%d",
]


def parse_date(date_text: str):
    """
    تحويل النص إلى date.
    """

    if not date_text:
        return None

    date_text = normalize_text(
        date_text
    )

   
    date_text = re.sub(
        r"[^0-9/\-.]",
        "",
        date_text
    )

    for fmt in DATE_FORMATS:

        try:

            return datetime.strptime(
                date_text,
                fmt
            ).date()

        except ValueError:
            continue

    return None



def render_page_image(
    pdf_path: str,
    page_number: int
):
    """
    تحويل صفحة PDF إلى صورة.
    """

    try:

        with pymupdf.open(pdf_path) as doc:

            page = doc[page_number - 1]

            pix = page.get_pixmap(
                dpi=OCR_DPI,
                alpha=False
            )

            image_bytes = pix.tobytes(
                "png"
            )

            return Image.open(
                io.BytesIO(image_bytes)
            )

    except Exception as error:

        print(
            f"[ERROR] Failed to render page: {error}"
        )

        return None



def extract_date_from_region(
    image: Image.Image,
    region
):
    """
    استخراج تاريخ من منطقة محددة.

    region:
        (x1, y1, x2, y2)
    """

    if region is None:

        return None, None

    x1, y1, x2, y2 = region

    cropped = image.crop(
        (x1, y1, x2, y2)
    )

   
    scale = 2

    cropped = cropped.resize(
        (
            cropped.width * scale,
            cropped.height * scale
        )
    )

    cropped = ImageOps.grayscale(
        cropped
    )

    cropped = ImageOps.autocontrast(
        cropped
    )

    
    config = (
        "--psm 7 "
        "-c tessedit_char_whitelist=0123456789/-. "
    )

    text = pytesseract.image_to_string(
        cropped,
        lang="eng",
        config=config
    ).strip()

    parsed_date = parse_date(
        text
    )

    return parsed_date, text




def check_activity_dates(
    pdf_path: str,
    page_number: int
) -> dict:
    """
    استخراج تاريخ بدء النشاط وتاريخ الانتهاء
    من المناطق المحددة.
    """

    
    if (
        START_DATE_REGION is None
        or END_DATE_REGION is None
    ):

        return {
            "status": "NEEDS_CONFIGURATION",
            "message": (
                "Start/End date coordinates "
                "have not been configured yet."
            ),
            "start_date": None,
            "end_date": None,
        }

    image = render_page_image(
        pdf_path,
        page_number
    )

    if image is None:

        return {
            "status": "ERROR",
            "message": (
                "Could not render tax card page."
            ),
            "start_date": None,
            "end_date": None,
        }

    # Start date
    start_date, start_raw = extract_date_from_region(
        image,
        START_DATE_REGION
    )

    # End date
    end_date, end_raw = extract_date_from_region(
        image,
        END_DATE_REGION
    )

       

    if start_date is None:

        return {
            "status": "NEEDS_REVIEW",
            "message": (
                f"Could not read start date. "
                f"OCR result: {start_raw!r}"
            ),
            "start_date": None,
            "end_date": end_date,
        }

    

    if end_date is None:

        return {
            "status": "NEEDS_REVIEW",
            "message": (
                f"Could not read end date. "
                f"OCR result: {end_raw!r}"
            ),
            "start_date": start_date,
            "end_date": None,
        }

    

    if end_date < start_date:

        return {
            "status": "INVALID",
            "message": (
                "End date is earlier than start date."
            ),
            "start_date": start_date,
            "end_date": end_date,
        }

    today = date.today()

    

    if start_date > today:

        return {
            "status": "INVALID",
            "message": (
                "Activity has not started yet."
            ),
            "start_date": start_date,
            "end_date": end_date,
        }

   

    if end_date < today:

        return {
            "status": "EXPIRED",
            "message": (
                f"Activity expired on {end_date}."
            ),
            "start_date": start_date,
            "end_date": end_date,
        }

    

    return {
        "status": "VALID",
        "message": (
            "Activity is currently valid."
        ),
        "start_date": start_date,
        "end_date": end_date,
    }




def check_tax_card(
    pdf_path: str
) -> dict:

    print(
        "\n========================================"
    )

    print(
        "TAX CARD DOCUMENT CHECK"
    )

    print(
        "========================================"
    )

    
    file_path = Path(
        pdf_path
    )

    if not file_path.is_file():

        print(
            "\n❌ FAIL"
        )

        print(
            f"PDF file not found:\n{pdf_path}"
        )

        return {
            "status": "FILE_NOT_FOUND"
        }

    if file_path.suffix.lower() != ".pdf":

        print(
            "\n❌ FAIL"
        )

        print(
            "The selected file is not a PDF."
        )

        return {
            "status": "INVALID_FILE"
        }

    
    pages, method = extract_pages(
        pdf_path
    )

    print(
        f"\nExtraction method: {method}"
    )

    if not pages:

        print(
            "\n❌ FAIL"
        )

        print(
            "Could not read any pages."
        )

        return {
            "status": "READ_ERROR"
        }

    

    print(
        "\n========================================"
    )

    print(
        "PAGE ANALYSIS"
    )

    print(
        "========================================"
    )

    found_pages = []
    all_matches = []
    all_read_text = []

    for page_number, page_text in enumerate(
        pages,
        start=1
    ):

        score, matches = analyze_tax_card_indicators(
            page_text
        )

        is_tax_card = is_tax_card_document(
            page_text
        )

        print(
            "\nREAD TEXT FROM THIS PAGE:"
        )
        print(
            "----------------------------------------"
        )

        if page_text.strip():
            print(
                page_text.strip()
            )
        else:
            print(
                "No readable text found."
            )

        print(
            "----------------------------------------"
        )

        for indicator in matches:
            if indicator not in all_matches:
                all_matches.append(indicator)

        all_read_text.append(
            f"PAGE {page_number}\n{page_text.strip()}"
        )

        print(
            f"\nPage {page_number}"
        )

        print(
            f"Score: {score}"
        )

        if matches:

            print(
                "Matched indicators:"
            )

            for indicator in matches:

                print(
                    f"  ✅ {indicator}"
                )

        else:

            print(
                "Matched indicators: None"
            )

        if is_tax_card:

            print(
                "Result: ✅ TAX CARD DETECTED"
            )

            found_pages.append(
                page_number
            )

        else:

            print(
                "Result: ❌ Not a tax card"
            )

    

    full_read_text = "\n\n".join(all_read_text)

    if not found_pages:

        print(
            "\n========================================"
        )

        print(
            "❌ NOT FOUND"
        )

        print(
            "No tax card document was detected."
        )

        print(
            "========================================"
        )

        return {
            "status": "NOT_FOUND",
            "tax_card_pages": [],
            "reading_method": method,
            "matched_indicators": all_matches,
            "read_text": full_read_text
        }

    

    found_pages = sorted(
        set(found_pages)
    )

    tax_card_page = found_pages[0]

    print(
        "\n========================================"
    )

    print(
        "✅ TAX CARD FOUND"
    )

    print(
        f"Detected on page(s): {found_pages}"
    )

    

    date_result = check_activity_dates(
        pdf_path,
        tax_card_page
    )

    print(
        "\nActivity dates:"
    )

    print(
        f"Status: {date_result['status']}"
    )

    print(
        f"Message: {date_result['message']}"
    )

    if date_result["start_date"]:

        print(
            f"Start date: "
            f"{date_result['start_date']}"
        )

    if date_result["end_date"]:

        print(
            f"End date: "
            f"{date_result['end_date']}"
        )

    print(
        "========================================"
    )

    return {
        "status": "FOUND",
        "tax_card_pages": found_pages,
        "reading_method": method,
        "matched_indicators": all_matches,
        "read_text": full_read_text,
        "date_check": date_result,
    }




def choose_pdf_files():

    root = tk.Tk()
    root.withdraw()

    root.attributes(
        "-topmost",
        True
    )

    file_paths = filedialog.askopenfilenames(
        title="Choose PDF documents",
        filetypes=[
            ("PDF files", "*.pdf"),
            ("All files", "*.*"),
        ],
    )

    root.destroy()

    return list(file_paths)




if __name__ == "__main__":

    print(
        "Choose the PDF documents you want to check..."
    )

    pdf_paths = choose_pdf_files()

    if not pdf_paths:

        print(
            "\n❌ No files selected."
        )

    else:

        print(
            f"\nSelected {len(pdf_paths)} PDF file(s)."
        )

        all_results = []

        
        for index, pdf_path in enumerate(
            pdf_paths,
            start=1
        ):

            print("\n")
            print("=" * 70)
            print(
                f"DOCUMENT {index} OF {len(pdf_paths)}"
            )
            print("=" * 70)

            print(
                f"File: {pdf_path}"
            )

            result = check_tax_card(
                pdf_path
            )

            all_results.append({
                "file": Path(pdf_path).name,
                "result": result
            })

        
        print("\n")
        print("=" * 70)
        print("FINAL SUMMARY - NEW VERSION")
        print("=" * 70)

        found_count = 0
        not_found_count = 0

        for item in all_results:
            file_name = item["file"]
            result = item["result"]
            status = result.get("status")

            print()
            print(f"FILE: {file_name}")

            if status == "FOUND":
                found_count += 1
                print("STATUS: TAX CARD FOUND")
            else:
                not_found_count += 1
                print(f"STATUS: {status}")

            method = result.get("reading_method")
            if method:
                print(f"READING METHOD: {method.upper()}")

            pages = result.get("tax_card_pages", [])
            print(f"DETECTED ON PAGE(S): {pages}")

            matches = result.get("matched_indicators", [])
            print("WHAT WAS FOUND:")

            english_names = {
                "جمهورية مصر العربية": "Arab Republic of Egypt",
                "وزارة المالية": "Ministry of Finance",
                "مصلحة الضرائب المصرية": "Egyptian Tax Authority",
                "مصلحة الضرائب": "Tax Authority",
            }

            if matches:
                for indicator in matches:
                    print(
                        f"  FOUND: {english_names.get(indicator, indicator)}"
                    )
            else:
                print("  NONE")

            date_check = result.get("date_check")
            if date_check:
                print(
                    f"ACTIVITY STATUS: {date_check.get('status')}"
                )
                print(
                    f"MESSAGE: {date_check.get('message')}"
                )

                if date_check.get("start_date"):
                    print(
                        f"START DATE: {date_check['start_date']}"
                    )

                if date_check.get("end_date"):
                    print(
                        f"END DATE: {date_check['end_date']}"
                    )

            print()
            print("TEXT READ FROM DOCUMENT:")
            print("-" * 70)

            read_text = result.get("read_text", "")

            if read_text.strip():
                for line in read_text.splitlines():
                    line = line.strip()
                    if line and not line.startswith("PAGE "):
                        print(line)
            else:
                print("NO TEXT READ")

            print("-" * 70)

        print()
        print(f"TOTAL FILES: {len(all_results)}")
        print(f"TAX CARD FOUND: {found_count}")
        print(f"TAX CARD NOT FOUND / FAILED: {not_found_count}")
        print("=" * 70)