from pathlib import Path
from typing import List, Optional, Dict
import re

def extract_tracking_code(filename: str) -> Optional[str]:
    """
    استخراج کد رهگیری از ابتدای نام فایل
    مثال: "Docs_5034_proposal.pdf" → "5034"
    """
    match = re.search(r'[_\-](\d{4,6})[_\-]', filename)
    if match:
        return match.group(1)
    return None

# def contains_thesis_keyword(filename: str) -> bool:
#     """
#     بررسی اینکه آیا نام فایل شامل کلمات کلیدی پایان‌نامه است یا نه
#     """
#     filename_lower = filename.lower()
#     return any(keyword.lower() in filename_lower for keyword in THESIS_KEYWORDS)

def normalize_filename(filename: str) -> str:
    """
    نرمال‌سازی نام فایل برای مقایسه (حذف اعداد، فاصله، خط تیره)
    مثال: "Docs_5034_proposal_v2.pdf" → "docsproposalpdf"
    """
    # حذف پسوند
    name_without_ext = Path(filename).stem
    # حذف اعداد و کاراکترهای خاص
    normalized = re.sub(r'[\d\-_\s\.]+', '', name_without_ext)
    return normalized.lower()

def group_similar_files(files: List[Path]) -> Dict[str, List[Path]]:
    """
    گروه‌بندی فایل‌های مشابه بر اساس کد رهگیری و نام نرمال‌شده
    
    Returns:
        dict: کلید = "code_normalized_name", مقدار = لیست فایل‌های مشابه
    """
    groups = {}
    
    for file_path in files:
        code = extract_tracking_code(file_path.name)
        normalized = normalize_filename(file_path.name)
        
        # ساخت کلید یکتا
        key = f"{code}_{normalized}" if code else normalized
        
        if key not in groups:
            groups[key] = []
        groups[key].append(file_path)
    
    return groups

def select_largest_file(files: List[Path]) -> Path:
    """
    از بین لیست فایل‌ها، فایل با بیشترین حجم را انتخاب می‌کند
    """
    return max(files, key=lambda f: f.stat().st_size)

def filter_files_for_conversion(
    downloaded_files_list: List[Dict],
    tracking_code: str
) -> List[Dict]:
    """
    فیلتر هوشمند فایل‌های دانلود شده در همین دور (نه کل پوشه!)
    
    شرایط:
    1. فقط فایل‌هایی با کلمات کلیدی thesis/proposal/...
    2. از بین فایل‌های مشابه، فایل با حجم بیشتر
    
    Args:
        downloaded_files_list: لیست فایل‌های دانلود شده در این iteration
            مثال: [{'نام فایل': '...', 'مسیر': '...', 'تاریخ': '...'}, ...]
        tracking_code: کد رهگیری برای لاگ
        
    Returns:
        لیست فایل‌های فیلتر شده (همان ساختار ورودی)
    """
    if not downloaded_files_list:
        print(f" [{tracking_code}] لیست فایل‌ها خالی است")
        return []
    
    print(f"\n [{tracking_code}] شروع فیلتر فایل‌ها")
    print(f" تعداد فایل‌های دانلود شده: {len(downloaded_files_list)}")
    
    # 1 فیلتر: فقط فایل‌هایی با کلمات کلیدی
    valid_files = []
    for file_info in downloaded_files_list:
        file_name = file_info.get('نام فایل', '')
        file_path = Path(file_info.get('مسیر', ''))

        ext = file_path.suffix.lower()
        if ext in {'.pdf', '.docx'} and file_path.exists():
            valid_files.append(file_info)
            print(f"       {file_name}")

    print(f"[{tracking_code}] تعداد فایل های آماده تبدیل :{len(valid_files)}")

    # 2 اگر یکی بود، همونو برگردون
    if len(valid_files) == 1:
        print(f" یک فایل منحصربه‌فرد انتخاب شد: {valid_files[0]['نام فایل']}")
        return valid_files
    
    # 3 گروه‌بندی فایل‌های مشابه (بر اساس نام نرمال شده)
    groups = {}
    for file_info in valid_files:
        file_name = file_info.get('نام فایل', '')
        normalized = normalize_filename(file_name)
        
        if normalized not in groups:
            groups[normalized] = []
        groups[normalized].append(file_info)
    
    print(f"\n تعداد گروه‌ها: {len(groups)}")
    
    # 4 از هر گروه، بزرگترین را انتخاب کن
    selected_files = []
    for group_name, files in groups.items():
        if len(files) > 1:
            print(f"\n   گروه '{group_name}': {len(files)} فایل")
            
            # انتخاب بزرگترین بر اساس حجم فایل
            largest = None
            largest_size = 0
            
            for f in files:
                file_path = Path(f['مسیر'])
                if file_path.exists():
                    size = file_path.stat().st_size
                    size_mb = size / (1024 * 1024)
                    marker = ""
                    
                    if size > largest_size:
                        largest_size = size
                        largest = f
                        marker = "✅"
                    
                    print(f"      {marker} {f['نام فایل']} ({size_mb:.2f} MB)")
            
            if largest:
                selected_files.append(largest)
        else:
            selected_files.append(files[0])
            print(f"\n   📄 {files[0]['نام فایل']}")
    
    print(f"\n [{tracking_code}] تعداد فایل‌های نهایی: {len(selected_files)}")
    return selected_files