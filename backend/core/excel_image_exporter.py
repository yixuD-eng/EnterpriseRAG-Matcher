"""
Excel to Image Exporter using win32 COM
Uses Excel's CopyPicture + Windows clipboard to capture sheet regions as images.
"""

import os
import sys
import struct
import tempfile
import gc
import shutil
from pathlib import Path
from typing import List, Optional, Tuple
from contextlib import contextmanager

from PIL import Image, ImageEnhance, ImageFilter

# 延迟导入 win32 模块（在清理 gen_py 缓存之后）
_imported_win32_modules = False

def _ensure_win32_modules():
    """确保 win32 模块已正确导入"""
    global _imported_win32_modules
    if not _imported_win32_modules:
        import win32com.client
        import win32clipboard
        import win32gui
        import win32ui
        import win32con
        # 将模块注入到全局命名空间，供 context managers 使用
        globals()['win32clipboard'] = win32clipboard
        globals()['win32gui'] = win32gui
        globals()['win32ui'] = win32ui
        globals()['win32con'] = win32con
        _imported_win32_modules = True

from backend.utils.logger import setup_logger

logger = setup_logger("excel_image_exporter")


@contextmanager
def safe_window_dc(hwnd):
    """安全获取窗口 DC，确保资源释放"""
    hwndDC = None
    mfcDC = None
    saveDC = None
    saveBitMap = None
    try:
        hwndDC = win32gui.GetWindowDC(hwnd)
        mfcDC = win32ui.CreateDCFromHandle(hwndDC)
        saveDC = mfcDC.CreateCompatibleDC()
        saveBitMap = win32ui.CreateBitmap()
        saveBitMap.CreateCompatibleBitmap(mfcDC, 1, 1)  # 先创建小尺寸
        saveDC.SelectObject(saveBitMap)
        yield saveDC, mfcDC, saveBitMap, hwndDC
    finally:
        if saveBitMap:
            try:
                win32gui.DeleteObject(saveBitMap.GetHandle())
            except Exception:
                pass
        if saveDC:
            try:
                saveDC.DeleteDC()
            except Exception:
                pass
        if mfcDC:
            try:
                mfcDC.DeleteDC()
            except Exception:
                pass
        if hwndDC:
            try:
                win32gui.ReleaseDC(hwnd, hwndDC)
            except Exception:
                pass
        # 强制垃圾回收
        gc.collect()


@contextmanager
def safe_clipboard():
    """安全操作剪贴板，确保关闭"""
    clipboard_open = False
    try:
        win32clipboard.OpenClipboard(None)
        clipboard_open = True
        yield
    finally:
        if clipboard_open:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass


class ExcelImageExporter:
    """
    Export Excel sheets as images using win32 COM.

    This class uses Excel's CopyPicture method via the Windows clipboard
    to capture sheet regions as high-quality images suitable for VLM analysis.

    Usage:
        exporter = ExcelImageExporter(dpi=150, max_rows_per_page=50)
        wb = excel.Workbooks.Open(filepath)
        sheet = wb.Worksheets(1)
        image_paths = exporter.export_sheet_as_images(sheet, output_dir)
    """

    def __init__(self, dpi: int = 150, max_rows_per_page: int = 50):
        """
        Initialize the exporter.

        Args:
            dpi: Target DPI for output images. Higher = more readable text.
            max_rows_per_page: Maximum rows per image. Fewer rows = larger text.
        """
        if sys.platform != "win32":
            raise RuntimeError("Excel image export requires Windows")

        self.dpi = dpi
        self.max_rows_per_page = max_rows_per_page
        self._check_dependencies()

    def _check_dependencies(self):
        """Verify required libraries are available"""
        try:
            import win32com.client
            import win32clipboard
            from PIL import Image, ImageEnhance, ImageFilter
        except ImportError as e:
            raise RuntimeError(f"Missing dependency: {e}. Install: pip install pywin32 Pillow")

    def export_sheet_as_images(
        self,
        sheet,
        output_dir: str,
        sheet_name: Optional[str] = None
    ) -> List[str]:
        """
        Export an Excel sheet as one or more images.

        Args:
            sheet: Excel Worksheet COM object
            output_dir: Directory to save images
            sheet_name: Optional name for naming (defaults to sheet.Index)

        Returns:
            List of absolute paths to saved PNG images
        """
        Path(output_dir).mkdir(parents=True, exist_ok=True)

        used_range = sheet.UsedRange
        if not used_range or used_range.Rows.Count == 0:
            logger.warning(f"Sheet has no data: {sheet.Name}")
            return []

        # Calculate page breaks
        page_breaks = self._calculate_page_breaks(sheet)
        sheet_id = sheet_name or f"sheet_{sheet.Index}"

        image_paths = []
        for page_idx, (start_row, end_row) in enumerate(page_breaks):
            try:
                range_str = self._build_range_string(start_row, end_row, used_range.Columns.Count)
                image = self._capture_range_as_image(sheet, range_str)

                if image:
                    # 验证图片有效性
                    if not self._validate_image(image):
                        logger.error(f"Page {page_idx + 1}: Invalid image generated")
                        continue

                    optimized = self._optimize_for_vlm(image)
                    filename = f"{sheet_id}_page_{page_idx + 1}.png"
                    filepath = str(Path(output_dir) / filename)
                    optimized.save(filepath, "PNG", dpi=(self.dpi, self.dpi))
                    image_paths.append(filepath)
                    logger.info(f"Exported: {filepath}")

                    # 显式释放内存
                    del image
                    del optimized
                    gc.collect()
            except Exception as e:
                logger.error(f"Failed to export page {page_idx + 1}: {e}")
                continue

        return image_paths

    def _validate_image(self, image: Image.Image) -> bool:
        """验证图片有效性"""
        if image is None:
            return False
        try:
            if image.width < 10 or image.height < 10:
                logger.warning(f"Image too small: {image.width}x{image.height}")
                return False
            if image.width > 10000 or image.height > 10000:
                logger.warning(f"Image too large: {image.width}x{image.height}")
                return False
            # 尝试访问像素数据验证
            _ = image.getpixel((0, 0))
            return True
        except Exception as e:
            logger.error(f"Image validation failed: {e}")
            return False

    def _capture_range_as_image(self, sheet, range_str: str) -> Optional[Image.Image]:
        """
        Capture a cell range as a PIL Image using CopyPicture + clipboard.
        Falls back to screenshot if CopyPicture fails.
        """
        import win32com.client
        import win32clipboard
        import win32gui
        import win32ui
        import win32con
        from ctypes import windll

        # Select the target range
        target_range = sheet.Range(range_str)
        target_range.Select()

        # Try CopyPicture first
        try:
            sheet.Application.Selection.CopyPicture(
                Appearance=1,  # xlPrinter
                Format=2       # xlPicture
            )
        except Exception as copy_error:
            logger.warning(f"CopyPicture failed: {copy_error}, trying screenshot method")
            return self._capture_range_screenshot(sheet, range_str)

        # Retrieve from clipboard
        image = None
        with safe_clipboard():
            # Try enhanced metafile first (vector, best quality)
            if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_ENHMETAFILE):
                logger.debug("Using enhanced metafile format")
                image = self._clipboard_enh_metafile_to_image()
                if image is not None:
                    return image

            # Fall back to DIB (device-independent bitmap)
            if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_DIB):
                logger.debug("Using DIB format")
                image = self._clipboard_dib_to_image()
            elif win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_BITMAP):
                logger.debug("Using bitmap format")
                image = self._clipboard_bitmap_to_image()

        # If clipboard failed, try screenshot
        if image is None:
            image = self._capture_range_screenshot(sheet, range_str)

        return image

    def _capture_range_screenshot(self, sheet, range_str: str) -> Optional[Image.Image]:
        """
        Fallback: Make Excel visible and take a screenshot of the selected range.

        注意: 此方法需要 Excel 窗口可见，且只能截取屏幕上可见的区域。
        对于完整准确的内容捕获，推荐使用 CopyPicture + clipboard 方法。
        """
        import win32gui
        import win32ui
        import win32con
        import win32api
        from ctypes import windll, c_int, byref

        try:
            # 获取 Excel 主窗口
            hwnd = win32gui.FindWindow("XLMAIN", None)
            if not hwnd:
                hwnd = win32gui.FindWindow(None, "Microsoft Excel")
            if not hwnd:
                logger.error("Excel window not found")
                return None

            # 获取选中区域的信息
            try:
                # 获取当前选中区域
                selection = sheet.Application.Selection
                if selection is None:
                    logger.error("No selection found")
                    return None

                # 获取选中区域的屏幕坐标
                app_hwnd = win32gui.FindWindow("EXCEL6", None) or win32gui.FindWindow("EXCEL7", None)
                if not app_hwnd:
                    app_hwnd = hwnd

                # 获取窗口矩形
                app_left, app_top, app_right, app_bottom = win32gui.GetWindowRect(app_hwnd)

                # 获取选中区域的范围
                pixels_per_point = 4 / 3

                range_left = selection.Left * pixels_per_point
                range_top = selection.Top * pixels_per_point
                range_width = selection.Width * pixels_per_point
                range_height = selection.Height * pixels_per_point

                logger.debug(f"Range bounds (pixels): {range_left}, {range_top}, {range_width}, {range_height}")

                # 获取整个窗口的设备上下文
                with safe_window_dc(app_hwnd) as (saveDC, mfcDC, saveBitMap, hwndDC):
                    # 创建与窗口兼容的 DC 和 bitmap
                    window_width = app_right - app_left
                    window_height = app_bottom - app_top

                    # 重新创建正确大小的 bitmap
                    saveBitMap.CreateCompatibleBitmap(mfcDC, window_width, window_height)
                    saveDC.SelectObject(saveBitMap)

                    # 打印窗口内容
                    windll.user32.PrintWindow(app_hwnd, saveDC.GetSafeHdc(), 2)  # 2 = PRW_CLIENT

                    # 转换为 PIL Image
                    bmpinfo = saveBitMap.GetInfo()
                    bmpstr = saveBitMap.GetBitmapBits(True)

                    full_img = Image.frombuffer(
                        'RGB',
                        (bmpinfo['bmWidth'], bmpinfo['bmHeight']),
                        bmpstr, 'raw', 'BGRX', 0, 1
                    )

                    # 裁剪出选中区域
                    crop_left = max(0, int(range_left))
                    crop_top = max(0, int(range_top))
                    crop_right = min(full_img.width, int(range_left + range_width))
                    crop_bottom = min(full_img.height, int(range_top + range_height))

                    if crop_right <= crop_left or crop_bottom <= crop_top:
                        logger.warning(f"Invalid crop region: {crop_left}, {crop_top}, {crop_right}, {crop_bottom}")
                        return full_img

                    cropped_img = full_img.crop((crop_left, crop_top, crop_right, crop_bottom))

                    logger.info(f"Screenshot: full={full_img.width}x{full_img.height}, cropped={cropped_img.width}x{cropped_img.height}")

                    return cropped_img

            except Exception as e:
                logger.error(f"Failed to get selection bounds: {e}")
                # 回退到截取整个窗口
                with safe_window_dc(hwnd) as (saveDC, mfcDC, saveBitMap, hwndDC):
                    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
                    width = right - left
                    height = bottom - top

                    saveBitMap.CreateCompatibleBitmap(mfcDC, width, height)
                    saveDC.SelectObject(saveBitMap)
                    windll.user32.PrintWindow(hwnd, saveDC.GetSafeHdc(), 0)

                    bmpinfo = saveBitMap.GetInfo()
                    bmpstr = saveBitMap.GetBitmapBits(True)
                    img = Image.frombuffer(
                        'RGB',
                        (bmpinfo['bmWidth'], bmpinfo['bmHeight']),
                        bmpstr, 'raw', 'BGRX', 0, 1
                    )
                    return img

        except Exception as e:
            logger.error(f"Screenshot capture failed: {e}")
            return None

    def _clipboard_bitmap_to_image(self) -> Optional[Image.Image]:
        """Convert bitmap from clipboard to PIL Image"""
        import win32clipboard
        import win32gui

        try:
            # 获取 bitmap 句柄
            bitmap_handle = win32clipboard.GetClipboardData(win32clipboard.CF_BITMAP)
            if not bitmap_handle:
                return None

            # 创建设备上下文
            screen_dc = win32gui.GetDC(0)
            mem_dc = win32gui.CreateCompatibleDC(screen_dc)

            # 选择 bitmap 到 DC
            old_bitmap = win32gui.SelectObject(mem_dc, bitmap_handle)

            # 获取 bitmap 的信息
            bmi = win32gui.GetObject(bitmap_handle)
            width = bmi.bmWidth
            height = bmi.bmHeight

            # 创建兼容的 bitmap
            compat_bitmap = win32gui.CreateCompatibleBitmap(screen_dc, width, height)
            win32gui.SelectObject(mem_dc, compat_bitmap)

            # 复制像素数据
            win32gui.BitBlt(mem_dc, 0, 0, width, height, screen_dc, 0, 0, win32con.SRCCOPY)

            # 获取位图数据
            bmpinfo = {
                'type': 0,
                'width': width,
                'height': height,
                'width_bytes': width * 4,
                'planes': 1,
                'bits_pixel': 32,
            }

            # 分配内存并获取位图数据
            from ctypes import create_string_buffer
            pixels_size = width * height * 4
            pixels = create_string_buffer(pixels_size)

            # 使用 GetDIBits 获取原始像素数据
            class BITMAPINFOHEADER(ctypes.Structure):
                _fields_ = [
                    ('biSize', ctypes.c_uint32),
                    ('biWidth', ctypes.c_int),
                    ('biHeight', ctypes.c_int),
                    ('biPlanes', ctypes.c_short),
                    ('biBitCount', ctypes.c_short),
                    ('biCompression', ctypes.c_uint32),
                    ('biSizeImage', ctypes.c_uint32),
                    ('biXPelsPerMeter', ctypes.c_long),
                    ('biYPelsPerMeter', ctypes.c_long),
                    ('biClrUsed', ctypes.c_uint32),
                    ('biClrImportant', ctypes.c_uint32),
                ]

            bmi_header = BITMAPINFOHEADER()
            bmi_header.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi_header.biWidth = width
            bmi_header.biHeight = -height  # 自上而下的位图
            bmi_header.biPlanes = 1
            bmi_header.biBitCount = 32
            bmi_header.biCompression = 0  # BI_RGB

            # 获取位图数据
            windll.gdi32.GetDIBits(
                mem_dc, bitmap_handle, 0, height,
                pixels, ctypes.byref(bmi_header), 0
            )

            # 转换为 PIL Image
            img = Image.frombuffer('RGBA', (width, height), pixels, 'raw', 'BGRA', 0, 1)

            # 清理
            win32gui.SelectObject(mem_dc, old_bitmap)
            win32gui.DeleteObject(compat_bitmap)
            win32gui.DeleteDC(mem_dc)
            win32gui.ReleaseDC(0, screen_dc)

            return img

        except Exception as e:
            logger.error(f"Failed to convert bitmap to PIL Image: {e}")
            return None

    def _clipboard_enh_metafile_to_image(self) -> Optional[Image.Image]:
        """Convert enhanced metafile (vector) from clipboard to PIL Image"""
        import win32clipboard
        import win32gui
        import win32ui
        from ctypes import create_string_buffer, byref, c_int
        from PIL import Image

        try:
            # 获取增强元文件句柄
            enh_metafile_handle = win32clipboard.GetClipboardData(win32clipboard.CF_ENHMETAFILE)
            if not enh_metafile_handle:
                return None

            # 获取元文件边界矩形
            class RECT(ctypes.Structure):
                _fields_ = [
                    ('left', ctypes.c_int),
                    ('top', ctypes.c_int),
                    ('right', ctypes.c_int),
                    ('bottom', ctypes.c_int),
                ]

            rect = RECT()
            # 先获取元文件大小
            size = windll.gdi32.GetEnhMetaFileBits(enh_metafile_handle, 0, None)
            if size == 0:
                return None

            # 分配内存
            bits = create_string_buffer(size)

            # 获取元文件数据
            if not windll.gdi32.GetEnhMetaFileBits(enh_metafile_handle, size, byref(bits)):
                return None

            # 创建一个内存 DC
            screen_dc = win32gui.GetDC(0)
            mem_dc = win32gui.CreateCompatibleDC(screen_dc)

            # 设置逻辑窗口范围
            target_width_mm = 210
            target_height_mm = 297

            # 创建设置逻辑窗口
            windll.gdi32.SetMapMode(mem_dc, win32con.MM_ANISOTROPIC)
            windll.gdi32.SetWindowExtEx(mem_dc, target_width_mm * 100, target_height_mm * 100, None)

            # 获取屏幕 DPI
            hdc_screen = win32gui.GetDC(0)
            dpi_x = win32gui.GetDeviceCaps(hdc_screen, win32con.LOGPIXELSX)
            win32gui.ReleaseDC(0, hdc_screen)

            # 设置视口
            viewport_width = int(target_width_mm * dpi_x / 25.4)
            viewport_height = int(target_height_mm * dpi_x / 25.4)
            windll.gdi32.SetViewportExtEx(mem_dc, viewport_width, viewport_height, None)

            # 创建兼容的 bitmap
            target_dpi = self.dpi
            output_width = int(target_width_mm * target_dpi / 25.4)
            output_height = int(target_height_mm * target_dpi / 25.4)

            # 限制最大尺寸
            max_dimension = 4096
            if output_width > max_dimension or output_height > max_dimension:
                scale = max_dimension / max(output_width, output_height)
                output_width = int(output_width * scale)
                output_height = int(output_height * scale)

            bitmap = win32ui.CreateBitmap()
            bitmap.CreateCompatibleBitmap(mem_dc, output_width, output_height)
            old_bitmap = win32gui.SelectObject(mem_dc, bitmap)

            # 填充白色背景
            win32gui.PatBlt(mem_dc, 0, 0, output_width, output_height, win32con.WHITENESS)

            # 播放元文件
            rect.left = 0
            rect.top = 0
            rect.right = target_width_mm * 100
            rect.bottom = target_height_mm * 100

            windll.gdi32.PlayEnhMetaFile(mem_dc, enh_metafile_handle, byref(rect))

            # 转换为 PIL Image
            bmpinfo = bitmap.GetInfo()
            bmpstr = bitmap.GetBitmapBits(True)

            img = Image.frombuffer(
                'RGB',
                (bmpinfo['bmWidth'], bmpinfo['bmHeight']),
                bmpstr, 'raw', 'BGRX', 0, 1
            )

            # 清理
            win32gui.SelectObject(mem_dc, old_bitmap)
            win32gui.DeleteObject(bitmap)
            win32gui.DeleteDC(mem_dc)
            win32gui.ReleaseDC(0, screen_dc)

            # 删除元文件句柄
            windll.gdi32.DeleteEnhMetaFile(enh_metafile_handle)

            logger.info(f"EMF converted: {img.width}x{img.height}")
            return img

        except Exception as e:
            logger.error(f"Failed to convert EMF to PIL Image: {e}")
            return None

    def _clipboard_dib_to_image(self) -> Optional[Image.Image]:
        """Convert DIB (Device Independent Bitmap) from clipboard to PIL Image"""
        import win32clipboard

        try:
            # CF_DIB provides a BITMAPINFO struct followed by pixel data
            dib_data = win32clipboard.GetClipboardData(win32clipboard.CF_DIB)

            if not dib_data or len(dib_data) < 40:
                return None

            # Parse BITMAPINFOHEADER
            biSize = struct.unpack_from('<I', dib_data, 0)[0]
            biWidth = struct.unpack_from('<i', dib_data, 4)[0]
            biHeight = struct.unpack_from('<i', dib_data, 8)[0]
            biPlanes = struct.unpack_from('<H', dib_data, 12)[0]
            biBitCount = struct.unpack_from('<H', dib_data, 14)[0]
            biCompression = struct.unpack_from('<I', dib_data, 16)[0]

            logger.debug(f"DIB: {biWidth}x{biHeight}, bitcount={biBitCount}, compression={biCompression}")

            # Handle negative height (top-down DIB)
            top_down = biHeight < 0
            if top_down:
                biHeight = -biHeight

            # 限制最大尺寸防止 OOM
            max_dimension = 8192
            if biWidth > max_dimension or biHeight > max_dimension:
                logger.error(f"DIB too large: {biWidth}x{biHeight}")
                return None

            # For BI_BITFIELDS (compression=3), we need color masks
            pixel_data = None
            image = None

            if biCompression == 3:  # BI_BITFIELDS
                # Color masks are at bytes 40-51 for 32-bit
                if biBitCount == 32 and len(dib_data) >= 52:
                    red_mask = struct.unpack_from('<I', dib_data, 40)[0]
                    green_mask = struct.unpack_from('<I', dib_data, 44)[0]
                    blue_mask = struct.unpack_from('<I', dib_data, 48)[0]
                    pixel_offset = 52
                    pixel_data = dib_data[pixel_offset:]
                    logger.debug(f"Bitfields: R={hex(red_mask)}, G={hex(green_mask)}, B={hex(blue_mask)}")

                    # Create BGRA image directly
                    image = Image.frombuffer(
                        'RGBA',
                        (biWidth, biHeight),
                        pixel_data,
                        'raw',
                        'BGRA',
                        0,
                        1
                    )
                    if not top_down:
                        image = image.transpose(Image.FLIP_TOP_BOTTOM)
                    return image

            elif biCompression == 0:  # BI_RGB
                # Calculate pixel data offset (header + optional palette)
                if biBitCount == 24:
                    palette_size = 0
                elif biBitCount == 32:
                    palette_size = 0
                elif biBitCount == 16:
                    # 16位 (5-5-5 或 5-6-5 格式) - 暂不支持，创建空白
                    logger.warning("16-bit BI_RGB not fully supported")
                    palette_size = 0
                    # 返回空白图像
                    image = Image.new('RGB', (biWidth, biHeight), (255, 255, 255))
                    if top_down:
                        image = image.transpose(Image.FLIP_TOP_BOTTOM)
                    return image
                elif biBitCount == 8:
                    palette_size = 256 * 4
                else:
                    palette_size = 0
                    # 其他位深，尝试创建空白图像
                    image = Image.new('RGB', (biWidth, biHeight), (255, 255, 255))
                    if top_down:
                        image = image.transpose(Image.FLIP_TOP_BOTTOM)
                    return image

                pixel_offset = biSize + palette_size
                pixel_data = dib_data[pixel_offset:]

            if pixel_data is None:
                logger.error(f"Unsupported DIB format: compression={biCompression}, bitcount={biBitCount}")
                return None

            # Create PIL Image from raw pixel data
            if biBitCount == 24:
                image = Image.frombuffer(
                    'RGB',
                    (biWidth, biHeight),
                    pixel_data,
                    'raw',
                    'BGR'
                )
            elif biBitCount == 32:
                image = Image.frombuffer(
                    'RGBA',
                    (biWidth, biHeight),
                    pixel_data,
                    'raw',
                    'BGRA'
                )
            else:
                logger.error(f"Unsupported bit count: {biBitCount}")
                return None

            # Flip if bottom-up (standard DIB)
            if not top_down:
                image = image.transpose(Image.FLIP_TOP_BOTTOM)

            return image

        except Exception as e:
            logger.error(f"Failed to convert DIB to PIL Image: {e}")
            return None

    def _calculate_page_breaks(self, sheet) -> List[Tuple[int, int]]:
        """Calculate row ranges for paginated export"""
        used_range = sheet.UsedRange
        if not used_range:
            return []

        start_row = used_range.Row
        end_row = start_row + used_range.Rows.Count - 1

        page_breaks = []
        current = start_row

        while current <= end_row:
            page_end = min(current + self.max_rows_per_page - 1, end_row)
            page_breaks.append((current, page_end))
            current = page_end + 1

        return page_breaks

    def _build_range_string(self, start_row: int, end_row: int, total_cols: int) -> str:
        """Build Excel range string like 'A1:Z50'"""
        def col_to_letter(n):
            result = ""
            while n > 0:
                n, remainder = divmod(n - 1, 26)
                result = chr(65 + remainder) + result
            return result

        start_col = "A"
        end_col = col_to_letter(total_cols)

        return f"{start_col}{start_row}:{end_col}{end_row}"

    def _optimize_for_vlm(self, image: Image.Image) -> Image.Image:
        """Optimize image for VLM readability"""
        # 确保 RGB
        if image.mode != "RGB":
            image = image.convert("RGB")

        # 限制最大尺寸，防止 OOM
        max_dimension = 2048  # VLM 最佳处理尺寸
        if max(image.width, image.height) > max_dimension:
            scale = max_dimension / max(image.width, image.height)
            new_size = (int(image.width * scale), int(image.height * scale))
            image = image.resize(new_size, Image.LANCZOS)
            logger.debug(f"Image resized from {image.width/scale:.0f}x{image.height/scale:.0f} to {new_size[0]}x{new_size[1]}")
            image.info["dpi"] = (self.dpi, self.dpi)

        # 增强对比度 for text
        enhancer = ImageEnhance.Contrast(image)
        image = enhancer.enhance(1.15)

        # 锐化 for text legibility
        image = image.filter(ImageFilter.SHARPEN)

        # 轻微 unsharp for edge crispness
        enhancer = ImageEnhance.Sharpness(image)
        image = enhancer.enhance(1.1)

        return image


# 便捷函数
def export_excel_to_images(
    filepath: str,
    output_dir: Optional[str] = None,
    dpi: int = 150,
    max_rows_per_page: int = 50
) -> List[str]:
    """
    将Excel文件导出为图片

    Args:
        filepath: Excel文件路径
        output_dir: 输出目录，默认使用系统临时目录
        dpi: 图片DPI
        max_rows_per_page: 每页最大行数

    Returns:
        图片路径列表
    """
    if sys.platform != "win32":
        raise RuntimeError("Excel image export requires Windows")

    # 清理 gen_py 缓存（在导入 win32com.client 之前）
    try:
        gen_py = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Temp', 'gen_py')
        if os.path.exists(gen_py):
            shutil.rmtree(gen_py, ignore_errors=True)
            print(f"[win32com] Cache cleared: {gen_py}")
    except Exception:
        pass

    import win32com.client

    # 确保 win32 模块已导入
    _ensure_win32_modules()

    if output_dir is None:
        output_dir = tempfile.gettempdir()

    exporter = ExcelImageExporter(dpi=dpi, max_rows_per_page=max_rows_per_page)

    excel = None
    wb = None
    try:
        excel = win32com.client.Dispatch("Excel.Application")
        excel.Visible = False
        excel.DisplayAlerts = False
        wb = excel.Workbooks.Open(os.path.abspath(filepath))

        all_image_paths = []
        for sheet_idx in range(1, wb.Worksheets.Count + 1):
            sheet = wb.Worksheets(sheet_idx)
            image_paths = exporter.export_sheet_as_images(
                sheet,
                output_dir,
                sheet_name=f"file{sheet_idx}"
            )
            all_image_paths.extend(image_paths)

        return all_image_paths

    finally:
        if wb:
            try:
                wb.Close(False)
            except Exception:
                pass
        if excel:
            try:
                excel.Quit()
            except Exception:
                pass
