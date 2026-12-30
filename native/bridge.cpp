// BloodRewind native bridge (C ABI, statically linked into the Blood exe).
// Windows 10/11 x64. Built with MSVC: cl /nologo /c /std:c++17 /EHsc /O2 /MT ...
//
// Sections: string helpers, OCR (Windows.Media.Ocr), GDI capture + frame checks,
// GDI+ JPEG encode/thumb/decode, tray icon thread, misc Win32 helpers.
#define NOMINMAX
#include <windows.h>
#include <shellapi.h>
#include <shlobj.h>
#include <objbase.h>
#include <gdiplus.h>

#include <winrt/base.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Globalization.h>
#include <winrt/Windows.Graphics.Imaging.h>
#include <winrt/Windows.Media.Ocr.h>
#include <winrt/Windows.Storage.h>
#include <winrt/Windows.Storage.Streams.h>

#include <atomic>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <cwchar>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#pragma comment(lib, "gdiplus.lib")
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "user32.lib")
#pragma comment(lib, "gdi32.lib")
#pragma comment(lib, "windowsapp.lib")

namespace {

thread_local std::string g_last_error;

void set_error(std::string s) { g_last_error = std::move(s); }

std::wstring widen(std::string const& s) {
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), nullptr, 0);
    std::wstring w((size_t)n, L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), w.data(), n);
    return w;
}

std::string narrow(std::wstring const& w) {
    if (w.empty()) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    std::string s((size_t)n, '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), s.data(), n, nullptr, nullptr);
    return s;
}

int copy_out(std::string const& s, char* out, int cap) {
    if (cap <= 0 || out == nullptr) return -1;
    int n = (int)s.size();
    int w = n < cap - 1 ? n : cap - 1;
    if (w > 0) memcpy(out, s.data(), (size_t)w);
    out[w] = '\0';
    return w;
}

// ---- OCR --------------------------------------------------------------------

winrt::Windows::Media::Ocr::OcrEngine cached_engine() {
    static winrt::Windows::Media::Ocr::OcrEngine engine = [] {
        auto e = winrt::Windows::Media::Ocr::OcrEngine::TryCreateFromUserProfileLanguages();
        if (!e) throw winrt::hresult_error(E_FAIL, L"no OCR engine for user profile languages");
        return e;
    }();
    return engine;
}

std::string recognize_bitmap(winrt::Windows::Graphics::Imaging::SoftwareBitmap const& bitmap) {
    auto result = cached_engine().RecognizeAsync(bitmap).get();
    return narrow(std::wstring(result.Text().c_str()));
}

int recognize_bgra_raw(const unsigned char* pixels, int w, int h, char* out, int cap) {
    const size_t bytes = (size_t)w * 4u * (size_t)h;
    winrt::Windows::Storage::Streams::DataWriter writer;
    writer.WriteBytes(winrt::array_view<uint8_t const>(pixels, (uint32_t)bytes));
    auto buffer = writer.DetachBuffer();
    auto bitmap = winrt::Windows::Graphics::Imaging::SoftwareBitmap::CreateCopyFromBuffer(
        buffer,
        winrt::Windows::Graphics::Imaging::BitmapPixelFormat::Bgra8,
        w,
        h,
        winrt::Windows::Graphics::Imaging::BitmapAlphaMode::Ignore);
    auto text = recognize_bitmap(bitmap);
    return copy_out(text, out, cap);
}

// ---- GDI capture --------------------------------------------------------------

void ensure_dpi() {
    static std::once_flag once;
    std::call_once(once, [] { SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2); });
}

// ---- GDI+ ---------------------------------------------------------------------

ULONG_PTR g_gdiplus_token = 0;
std::once_flag g_gdiplus_once;

void ensure_gdiplus() {
    std::call_once(g_gdiplus_once, [] {
        Gdiplus::GdiplusStartupInput input;
        Gdiplus::GdiplusStartup(&g_gdiplus_token, &input, nullptr);
    });
}

int jpeg_encoder_clsid(CLSID* clsid) {
    UINT num = 0, size = 0;
    Gdiplus::GetImageEncodersSize(&num, &size);
    if (size == 0) return -1;
    std::vector<unsigned char> buf(size);
    auto* info = reinterpret_cast<Gdiplus::ImageCodecInfo*>(buf.data());
    Gdiplus::GetImageEncoders(num, size, info);
    for (UINT i = 0; i < num; ++i) {
        if (wcscmp(info[i].MimeType, L"image/jpeg") == 0) {
            *clsid = info[i].Clsid;
            return (int)i;
        }
    }
    return -1;
}

Gdiplus::EncoderParameters make_jpeg_params(LONG quality) {
    Gdiplus::EncoderParameters params;
    params.Count = 1;
    params.Parameter[0].Guid = Gdiplus::EncoderQuality;
    params.Parameter[0].Type = Gdiplus::EncoderParameterValueTypeLong;
    params.Parameter[0].NumberOfValues = 1;
    params.Parameter[0].Value = &quality;
    return params;
}

// ---- tray state ---------------------------------------------------------------

std::atomic<long long> g_flags[8];
std::atomic<long long> g_stats[16];

constexpr UINT WM_TRAY_CB = WM_APP + 101;
constexpr UINT WM_TRAY_SETSTATE = WM_APP + 102;
constexpr UINT TRAY_UID = 1;

std::atomic<int> g_tray_events{0};
std::atomic<int> g_tray_state{0};
std::atomic<HWND> g_tray_hwnd{nullptr};
std::thread g_tray_thread;
HICON g_tray_icons[2] = {nullptr, nullptr};

HICON make_drop_icon(int size, bool paused) {
    BITMAPV5HEADER bi{};
    bi.bV5Size = sizeof(BITMAPV5HEADER);
    bi.bV5Width = size;
    bi.bV5Height = -size;
    bi.bV5Planes = 1;
    bi.bV5BitCount = 32;
    bi.bV5Compression = BI_BITFIELDS;
    bi.bV5RedMask = 0x00FF0000;
    bi.bV5GreenMask = 0x0000FF00;
    bi.bV5BlueMask = 0x000000FF;
    bi.bV5AlphaMask = 0xFF000000;

    HDC dc = GetDC(nullptr);
    void* bits = nullptr;
    HBITMAP color = CreateDIBSection(dc, reinterpret_cast<BITMAPINFO*>(&bi), DIB_RGB_COLORS, &bits, nullptr, 0);
    ReleaseDC(nullptr, dc);
    if (!color || !bits) return nullptr;

    auto* px = static_cast<unsigned int*>(bits);
    const float cx = (float)(size - 1) * 0.5f;
    const float cy = (float)size * 0.62f;
    const float r = (float)size * 0.27f;
    const float top = (float)size * 0.08f;
    for (int y = 0; y < size; ++y) {
        for (int x = 0; x < size; ++x) {
            float dx = (float)x - cx;
            float dy = (float)y - cy;
            bool inside = (dx * dx + dy * dy) <= r * r;
            if (!inside && (float)y < cy) {
                // triangle from the tip (cx, top) widening to the circle
                float t = ((float)y - top) / (cy - top);
                if (t >= 0.0f) {
                    float half = r * (0.18f + 0.82f * t);
                    if (dx >= -half && dx <= half) inside = true;
                }
            }
            // tiny specular highlight
            bool shine = inside && (((float)x - (cx - r * 0.35f)) * ((float)x - (cx - r * 0.35f)) + ((float)y - (cy - r * 0.25f)) * ((float)y - (cy - r * 0.25f)) <= (r * 0.22f) * (r * 0.22f));
            unsigned int c = 0u;
            if (inside) {
                // 0xAARRGGBB in memory (little-endian BGRA)
                if (paused) c = shine ? 0xFFE8E8E8u : 0xFF8A8A8Au;
                else c = shine ? 0xFFFFD9DDu : 0xFFD81F2Eu; // crimson drop
            }
            px[y * size + x] = c;
        }
    }

    // monochrome mask: all zero (use alpha)
    HBITMAP mask = CreateBitmap(size, size, 1, 1, nullptr);
    ICONINFO ii{};
    ii.fIcon = TRUE;
    ii.hbmMask = mask;
    ii.hbmColor = color;
    HICON icon = CreateIconIndirect(&ii);
    DeleteObject(color);
    DeleteObject(mask);
    return icon;
}

void tray_update(NOTIFYICONDATAW* nid) {
    int state = g_tray_state.load();
    nid->uFlags = NIF_ICON | NIF_TIP;
    nid->hIcon = g_tray_icons[state == 0 ? 0 : 1];
    wcscpy_s(nid->szTip, state == 0 ? L"BloodRewind - recording  (Ctrl+Shift+Space to search)"
                                    : L"BloodRewind - paused  (Ctrl+Shift+P to resume)");
    Shell_NotifyIconW(NIM_MODIFY, nid);
}

void tray_show_menu(HWND hwnd) {
    HMENU menu = CreatePopupMenu();
    if (!menu) return;
    AppendMenuW(menu, MF_STRING, 1, L"Search screens\tCtrl+Shift+Space");
    AppendMenuW(menu, MF_STRING, 2, g_tray_state.load() == 0 ? L"Pause recording\tCtrl+Shift+P" : L"Resume recording\tCtrl+Shift+P");
    AppendMenuW(menu, MF_SEPARATOR, 0, nullptr);
    AppendMenuW(menu, MF_STRING, 4, L"Quit BloodRewind");
    POINT pt{};
    GetCursorPos(&pt);
    SetForegroundWindow(hwnd);
    int cmd = (int)TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY, pt.x, pt.y, 0, hwnd, nullptr);
    DestroyMenu(menu);
    PostMessageW(hwnd, WM_NULL, 0, 0);
    if (cmd == 1) g_tray_events.fetch_or(1);
    else if (cmd == 2) g_tray_events.fetch_or(2);
    else if (cmd == 4) g_tray_events.fetch_or(4);
}

LRESULT CALLBACK tray_wnd_proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_TRAY_CB) {
        UINT ev = LOWORD(lp);
        if (ev == WM_LBUTTONUP || ev == WM_LBUTTONDBLCLK) {
            g_tray_events.fetch_or(1);
            return 0;
        }
        if (ev == WM_RBUTTONUP || ev == WM_CONTEXTMENU) {
            tray_show_menu(hwnd);
            return 0;
        }
        return 0;
    }
    if (msg == WM_TRAY_SETSTATE) {
        g_tray_state.store((int)wp);
        NOTIFYICONDATAW nid{};
        nid.cbSize = sizeof(nid);
        nid.hWnd = hwnd;
        nid.uID = TRAY_UID;
        tray_update(&nid);
        return 0;
    }
    if (msg == WM_CLOSE) {
        DestroyWindow(hwnd);
        return 0;
    }
    if (msg == WM_DESTROY) {
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

void tray_thread_main() {
    HINSTANCE hinst = GetModuleHandleW(nullptr);
    WNDCLASSW wc{};
    wc.lpfnWndProc = tray_wnd_proc;
    wc.hInstance = hinst;
    wc.lpszClassName = L"BloodRewindTrayWnd";
    RegisterClassW(&wc);
    HWND hwnd = CreateWindowExW(0, wc.lpszClassName, L"BloodRewind Tray", WS_OVERLAPPED, 0, 0, 0, 0, nullptr, nullptr, hinst, nullptr);
    if (!hwnd) return;
    g_tray_hwnd.store(hwnd);

    g_tray_icons[0] = make_drop_icon(32, false);
    g_tray_icons[1] = make_drop_icon(32, true);

    NOTIFYICONDATAW nid{};
    nid.cbSize = sizeof(nid);
    nid.hWnd = hwnd;
    nid.uID = TRAY_UID;
    nid.uFlags = NIF_ICON | NIF_MESSAGE | NIF_TIP;
    nid.uCallbackMessage = WM_TRAY_CB;
    nid.hIcon = g_tray_icons[0];
    wcscpy_s(nid.szTip, L"BloodRewind - recording  (Ctrl+Shift+Space to search)");
    Shell_NotifyIconW(NIM_ADD, &nid);
    g_tray_state.store(0);

    MSG msg;
    while (GetMessageW(&msg, nullptr, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    Shell_NotifyIconW(NIM_DELETE, &nid);
    if (g_tray_icons[0]) DestroyIcon(g_tray_icons[0]);
    if (g_tray_icons[1]) DestroyIcon(g_tray_icons[1]);
    g_tray_icons[0] = g_tray_icons[1] = nullptr;
    g_tray_hwnd.store(nullptr);
    UnregisterClassW(wc.lpszClassName, hinst);
}

} // namespace

// ---- C ABI --------------------------------------------------------------------

extern "C" {

int br_language_count() {
    try {
        winrt::init_apartment();
        return (int)winrt::Windows::Media::Ocr::OcrEngine::AvailableRecognizerLanguages().Size();
    } catch (...) { return -1; }
}

int br_max_dimension() {
    try { return (int)winrt::Windows::Media::Ocr::OcrEngine::MaxImageDimension(); } catch (...) { return -1; }
}

int br_last_error(char* out, int cap) {
    return copy_out(g_last_error, out, cap);
}

// scale: 1 = native, 2 = pixel-doubled (crisper recognition for small terminal/code text)
int br_ocr_bgra(const unsigned char* bgra, int width, int height, int stride, int scale, char* out, int cap) {
    if (!bgra || !out || cap <= 0 || width <= 0 || height <= 0 || stride < width * 4) return -1;
    try {
        winrt::init_apartment();
        std::vector<unsigned char> upscaled;
        const unsigned char* src = bgra;
        int w = width, h = height;
        if (scale >= 2) {
            int s = scale > 3 ? 3 : scale;
            long long nw = (long long)width * s, nh = (long long)height * s;
            if (nw <= br_max_dimension() && nh <= br_max_dimension()) {
                upscaled.resize((size_t)nw * (size_t)nh * 4u);
                w = (int)nw;
                h = (int)nh;
                for (int y = 0; y < height; ++y) {
                    for (int sy = 0; sy < s; ++sy) {
                        int dy = y * s + sy;
                        unsigned int* dst = reinterpret_cast<unsigned int*>(upscaled.data() + (size_t)dy * (size_t)w * 4u);
                        for (int x = 0; x < width; ++x) {
                            unsigned int p = *reinterpret_cast<const unsigned int*>(bgra + (size_t)y * (size_t)stride + (size_t)x * 4u);
                            for (int sx = 0; sx < s; ++sx) dst[x * s + sx] = p;
                        }
                    }
                }
                src = upscaled.data();
            }
        }
        return recognize_bgra_raw(src, w, h, out, cap);
    } catch (winrt::hresult_error const& e) {
        set_error("hresult 0x" + std::to_string((unsigned)e.code().value) + ": " + narrow(std::wstring(e.message().c_str())));
        return -3;
    } catch (std::exception const& e) {
        set_error(std::string("std::exception: ") + e.what());
        return -3;
    } catch (...) {
        set_error("unknown exception");
        return -3;
    }
}

int br_ocr_file(const char* utf8_png_path, char* out, int cap) {
    if (!utf8_png_path || !out || cap <= 0) return -1;
    try {
        winrt::init_apartment();
        auto path = widen(utf8_png_path);
        auto file = winrt::Windows::Storage::StorageFile::GetFileFromPathAsync(winrt::hstring{path}).get();
        auto stream = file.OpenAsync(winrt::Windows::Storage::FileAccessMode::Read).get();
        auto decoder = winrt::Windows::Graphics::Imaging::BitmapDecoder::CreateAsync(stream).get();
        auto bitmap = decoder.GetSoftwareBitmapAsync().get();
        auto text = recognize_bitmap(bitmap);
        return copy_out(text, out, cap);
    } catch (winrt::hresult_error const& e) {
        set_error("hresult 0x" + std::to_string((unsigned)e.code().value) + ": " + narrow(std::wstring(e.message().c_str())));
        return -3;
    } catch (std::exception const& e) {
        set_error(std::string("std::exception: ") + e.what());
        return -3;
    } catch (...) {
        set_error("unknown exception");
        return -3;
    }
}

int br_screen_width() { ensure_dpi(); return (int)GetSystemMetrics(SM_CXSCREEN); }
int br_screen_height() { ensure_dpi(); return (int)GetSystemMetrics(SM_CYSCREEN); }

int br_capture_bgra(unsigned char* out, int out_cap) {
    if (!out) return -1;
    ensure_dpi();
    int w = (int)GetSystemMetrics(SM_CXSCREEN);
    int h = (int)GetSystemMetrics(SM_CYSCREEN);
    if (w <= 0 || h <= 0) return -2;
    size_t need = (size_t)w * 4u * (size_t)h;
    if ((size_t)out_cap < need) return -3;

    HDC screen = GetDC(nullptr);
    if (!screen) return -4;
    HDC mem = CreateCompatibleDC(screen);
    if (!mem) { ReleaseDC(nullptr, screen); return -4; }
    BITMAPINFO bmi{};
    bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    bmi.bmiHeader.biWidth = w;
    bmi.bmiHeader.biHeight = -h;
    bmi.bmiHeader.biPlanes = 1;
    bmi.bmiHeader.biBitCount = 32;
    bmi.bmiHeader.biCompression = BI_RGB;
    void* bits = nullptr;
    HBITMAP dib = CreateDIBSection(mem, &bmi, DIB_RGB_COLORS, &bits, nullptr, 0);
    if (!dib || !bits) { DeleteDC(mem); ReleaseDC(nullptr, screen); return -5; }
    HGDIOBJ old = SelectObject(mem, dib);
    BOOL ok = BitBlt(mem, 0, 0, w, h, screen, 0, 0, SRCCOPY | CAPTUREBLT);
    GdiFlush();
    if (ok) memcpy(out, bits, need);
    SelectObject(mem, old);
    DeleteObject(dib);
    DeleteDC(mem);
    ReleaseDC(nullptr, screen);
    if (!ok) { set_error("BitBlt failed"); return -6; }
    return 0;
}

// Returns per-mille of sampled bytes that differ (0..1000). Frame buffers are BGRA.
int br_frame_diff_permille(const unsigned char* prev, const unsigned char* cur, int len) {
    if (!prev || !cur || len <= 0) return 1000;
    long long samples = 0, diff = 0;
    for (int i = 0; i < len; i += 11) {
        ++samples;
        if (prev[i] != cur[i]) ++diff;
    }
    if (samples == 0) return 1000;
    return (int)(diff * 1000 / samples);
}

// Per-mille of sampled pixels that are not near-black (blank/off frame detection).
int br_frame_ink_permille(const unsigned char* buf, int len) {
    if (!buf || len < 4) return 0;
    long long samples = 0, lit = 0;
    for (int i = 0; i + 3 < len; i += 4 * 23) {
        ++samples;
        int b = buf[i], g = buf[i + 1], r = buf[i + 2];
        int mx = b > g ? (b > r ? b : r) : (g > r ? g : r);
        if (mx > 24) ++lit;
    }
    if (samples == 0) return 0;
    return (int)(lit * 1000 / samples);
}

// Writes "exe_basename\0title" style: returns exe length (>=0), title copied into title_out.
// Returns negative when no foreground window.
int br_foreground(char* exe_out, int exe_cap, char* title_out, int title_cap) {
    HWND hwnd = GetForegroundWindow();
    if (!hwnd) return -1;
    if (title_out && title_cap > 0) {
        wchar_t wtitle[512];
        int n = GetWindowTextW(hwnd, wtitle, 511);
        if (n < 0) n = 0;
        wtitle[n] = 0;
        copy_out(narrow(std::wstring(wtitle, (size_t)n)), title_out, title_cap);
    }
    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    if (pid == 0) return -1;
    HANDLE proc = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!proc) return -1;
    wchar_t path[MAX_PATH * 2];
    DWORD cap = (DWORD)(sizeof(path) / sizeof(path[0]));
    bool ok = QueryFullProcessImageNameW(proc, 0, path, &cap) != 0;
    CloseHandle(proc);
    if (!ok) return -1;
    std::wstring full(path, cap);
    size_t pos = full.find_last_of(L"\\/");
    std::wstring base = pos == std::wstring::npos ? full : full.substr(pos + 1);
    std::string exe = narrow(base);
    return copy_out(exe, exe_out, exe_cap);
}

// ---- images -------------------------------------------------------------------

int br_save_jpeg(const unsigned char* bgra, int w, int h, int stride, const char* utf8_path, int quality) {
    if (!bgra || !utf8_path || w <= 0 || h <= 0 || stride < w * 4) return -1;
    ensure_gdiplus();
    CLSID clsid;
    if (jpeg_encoder_clsid(&clsid) < 0) return -2;
    Gdiplus::Bitmap bmp(w, h, stride, PixelFormat32bppRGB, const_cast<BYTE*>(bgra));
    if (bmp.GetLastStatus() != Gdiplus::Ok) return -3;
    LONG q = quality < 1 ? 1 : (quality > 100 ? 100 : quality);
    Gdiplus::EncoderParameters params = make_jpeg_params(q);
    std::wstring wpath = widen(utf8_path);
    Gdiplus::Status st = bmp.Save(wpath.c_str(), &clsid, &params);
    return st == Gdiplus::Ok ? 0 : -4;
}

// Scales the frame to max_w wide and encodes JPEG into out; returns byte length or negative.
int br_thumb_jpeg(const unsigned char* bgra, int w, int h, int stride, int max_w, int quality, unsigned char* out, int out_cap) {
    if (!bgra || !out || out_cap <= 0 || w <= 0 || h <= 0 || stride < w * 4 || max_w <= 0) return -1;
    ensure_gdiplus();
    CLSID clsid;
    if (jpeg_encoder_clsid(&clsid) < 0) return -2;
    int tw = w > max_w ? max_w : w;
    int th = (int)((long long)h * tw / w);
    if (th < 1) th = 1;
    Gdiplus::Bitmap src(w, h, stride, PixelFormat32bppRGB, const_cast<BYTE*>(bgra));
    if (src.GetLastStatus() != Gdiplus::Ok) return -3;
    Gdiplus::Bitmap dst(tw, th, PixelFormat32bppRGB);
    if (dst.GetLastStatus() != Gdiplus::Ok) return -3;
    {
        Gdiplus::Graphics g(&dst);
        g.SetInterpolationMode(Gdiplus::InterpolationModeHighQualityBilinear);
        g.SetPixelOffsetMode(Gdiplus::PixelOffsetModeHalf);
        g.DrawImage(&src, 0, 0, tw, th);
    }
    IStream* stream = nullptr;
    if (FAILED(CreateStreamOnHGlobal(nullptr, TRUE, &stream)) || !stream) return -4;
    LONG q = quality < 1 ? 1 : (quality > 100 ? 100 : quality);
    Gdiplus::EncoderParameters params = make_jpeg_params(q);
    Gdiplus::Status st = dst.Save(stream, &clsid, &params);
    if (st != Gdiplus::Ok) { stream->Release(); return -5; }
    STATSTG stat{};
    stream->Stat(&stat, STATFLAG_NONAME);
    LONGLONG size = (LONGLONG)stat.cbSize.QuadPart;
    HGLOBAL hg = nullptr;
    GetHGlobalFromStream(stream, &hg);
    void* data = hg ? GlobalLock(hg) : nullptr;
    int copied = -6;
    if (data && size > 0) {
        int n = size < (LONGLONG)out_cap ? (int)size : out_cap;
        memcpy(out, data, (size_t)n);
        copied = n;
    }
    if (data) GlobalUnlock(hg);
    stream->Release();
    return copied;
}

// Decodes JPEG bytes (thumbnail) into RGBA for ui.Window.upload_image.
// Returns 0 on success and writes w/h; negative on error.
int br_decode_jpeg_rgba(const unsigned char* jpeg, int jpeg_len, unsigned char* out, int out_cap, int* out_w, int* out_h) {
    if (!jpeg || jpeg_len <= 0 || !out || out_cap <= 0 || !out_w || !out_h) return -1;
    ensure_gdiplus();
    HGLOBAL hg = GlobalAlloc(GMEM_MOVEABLE, (SIZE_T)jpeg_len);
    if (!hg) return -2;
    void* hmem = GlobalLock(hg);
    if (!hmem) { GlobalFree(hg); return -2; }
    memcpy(hmem, jpeg, (size_t)jpeg_len);
    GlobalUnlock(hg);
    IStream* stream = nullptr;
    if (FAILED(CreateStreamOnHGlobal(hg, TRUE, &stream)) || !stream) { GlobalFree(hg); return -3; }
    int rc = -4;
    {
        Gdiplus::Bitmap src(stream);
        if (src.GetLastStatus() == Gdiplus::Ok) {
            int w = (int)src.GetWidth(), h = (int)src.GetHeight();
            if (w > 0 && h > 0 && (long long)w * h * 4 <= out_cap) {
                Gdiplus::Bitmap dst(w, h, PixelFormat32bppARGB);
                if (dst.GetLastStatus() == Gdiplus::Ok) {
                    {
                        Gdiplus::Graphics g(&dst);
                        g.DrawImage(&src, 0, 0, w, h);
                    }
                    Gdiplus::Rect rect(0, 0, w, h);
                    Gdiplus::BitmapData bd{};
                    if (dst.LockBits(&rect, Gdiplus::ImageLockModeRead, PixelFormat32bppARGB, &bd) == Gdiplus::Ok) {
                        for (int y = 0; y < h; ++y) {
                            const unsigned char* s = static_cast<const unsigned char*>(bd.Scan0) + (size_t)y * (size_t)bd.Stride;
                            unsigned char* d = out + (size_t)y * (size_t)w * 4u;
                            for (int x = 0; x < w; ++x) {
                                d[x * 4 + 0] = s[x * 4 + 2]; // R
                                d[x * 4 + 1] = s[x * 4 + 1]; // G
                                d[x * 4 + 2] = s[x * 4 + 0]; // B
                                d[x * 4 + 3] = 255;          // opaque
                            }
                        }
                        dst.UnlockBits(&bd);
                        *out_w = w;
                        *out_h = h;
                        rc = 0;
                    }
                }
            }
        }
    }
    stream->Release();
    return rc;
}

// ---- tray ---------------------------------------------------------------------

int br_tray_init() {
    if (g_tray_thread.joinable()) return 1;
    g_tray_events.store(0);
    g_tray_thread = std::thread(tray_thread_main);
    // wait briefly for the window handle so early state updates are not lost
    for (int i = 0; i < 100 && g_tray_hwnd.load() == nullptr; ++i) Sleep(10);
    return g_tray_hwnd.load() != nullptr ? 1 : 0;
}

void br_tray_set_state(int state) {
    g_tray_state.store(state == 0 ? 0 : 1);
    HWND hwnd = g_tray_hwnd.load();
    if (hwnd) PostMessageW(hwnd, WM_TRAY_SETSTATE, (WPARAM)(state == 0 ? 0 : 1), 0);
}

int br_tray_poll() { return g_tray_events.exchange(0); }

void br_tray_exit() {
    HWND hwnd = g_tray_hwnd.load();
    if (hwnd) PostMessageW(hwnd, WM_CLOSE, 0, 0);
    if (g_tray_thread.joinable()) g_tray_thread.join();
}

// ---- misc Win32 ----------------------------------------------------------------

long long br_now_unix() { return (long long)time(nullptr); }

// kind 0: "YYYY-MM-DD HH:MM:SS", 1: "YYYYMMDD", 2: "YYYY-MM-DD HH:MM", 3: "HH:MM:SS"
int br_fmt_time(long long ts, int kind, char* out, int cap) {
    if (!out || cap <= 0) return -1;
    time_t t = (time_t)ts;
    struct tm tmv{};
    localtime_s(&tmv, &t);
    const char* fmt = "%Y-%m-%d %H:%M:%S";
    if (kind == 1) fmt = "%Y%m%d";
    else if (kind == 2) fmt = "%Y-%m-%d %H:%M";
    else if (kind == 3) fmt = "%H:%M:%S";
    char buf[128];
    size_t n = strftime(buf, sizeof(buf), fmt, &tmv);
    return copy_out(std::string(buf, n), out, cap);
}

void br_sleep_ms(int ms) { if (ms > 0) Sleep((DWORD)ms); }

long long br_flag_get(int id) {
    if (id < 0 || id >= 8) return 0;
    return g_flags[id].load();
}
void br_flag_set(int id, long long value) {
    if (id >= 0 && id < 8) g_flags[id].store(value);
}

long long br_stat_get(int id) {
    if (id < 0 || id >= 16) return 0;
    return g_stats[id].load();
}
void br_stat_add(int id, long long delta) {
    if (id >= 0 && id < 16) g_stats[id].fetch_add(delta);
}
void br_stat_set(int id, long long value) {
    if (id >= 0 && id < 16) g_stats[id].store(value);
}

int br_open_path(const char* utf8_path) {
    if (!utf8_path) return 0;
    std::wstring w = widen(utf8_path);
    HINSTANCE r = ShellExecuteW(nullptr, L"open", w.c_str(), nullptr, nullptr, SW_SHOWNORMAL);
    return ((INT_PTR)r > 32) ? 1 : 0;
}

int br_delete_file(const char* utf8_path) {
    if (!utf8_path) return 0;
    std::wstring w = widen(utf8_path);
    if (DeleteFileW(w.c_str())) return 1;
    return GetLastError() == ERROR_FILE_NOT_FOUND ? 1 : 0;
}

long long br_file_size(const char* utf8_path) {
    if (!utf8_path) return -1;
    std::wstring w = widen(utf8_path);
    WIN32_FILE_ATTRIBUTE_DATA d{};
    if (!GetFileAttributesExW(w.c_str(), GetFileExInfoStandard, &d)) return -1;
    return ((long long)d.nFileSizeHigh << 32) | (long long)d.nFileSizeLow;
}

void br_copy(unsigned char* dst, const unsigned char* src, int len) {
    if (dst && src && len > 0) memcpy(dst, src, (size_t)len);
}

int br_make_dirs(const char* utf8_path) {
    if (!utf8_path) return 0;
    std::wstring w = widen(utf8_path);
    wchar_t full[32768];
    DWORD n = GetFullPathNameW(w.c_str(), 32768, full, nullptr);
    std::wstring abs = (n > 0 && n < 32768) ? std::wstring(full, n) : w;
    int rc = SHCreateDirectoryExW(nullptr, abs.c_str(), nullptr);
    return (rc == ERROR_SUCCESS || rc == ERROR_ALREADY_EXISTS || rc == ERROR_FILE_EXISTS) ? 1 : 0;
}

// Brings the palette window to the foreground so keyboard input reaches its search field.
// Called from the UI thread right after ui.Window.set_visible(true).
int br_focus_palette() {
    HWND h = FindWindowW(nullptr, L"BloodRewind");
    if (!h) return 0;
    HWND fg = GetForegroundWindow();
    DWORD cur_tid = GetCurrentThreadId();
    DWORD fg_tid = fg ? GetWindowThreadProcessId(fg, nullptr) : 0;
    DWORD tgt_tid = GetWindowThreadProcessId(h, nullptr);
    bool att1 = fg_tid != 0 && fg_tid != cur_tid && AttachThreadInput(cur_tid, fg_tid, TRUE) != 0;
    bool att2 = tgt_tid != 0 && tgt_tid != cur_tid && AttachThreadInput(cur_tid, tgt_tid, TRUE) != 0;
    typedef void (WINAPI *SwitchFn)(HWND, BOOL);
    HMODULE user = GetModuleHandleW(L"user32.dll");
    SwitchFn sw = user ? (SwitchFn)GetProcAddress(user, "SwitchToThisWindow") : nullptr;

    int ok = 0;
    // The shell only shows the panel; Windows' foreground lock can refuse activation on the first
    // try (especially when another app was just in front). Retry briefly with the usual unlocks.
    for (int attempt = 0; attempt < 15 && ok == 0; ++attempt) {
        ShowWindow(h, IsIconic(h) ? SW_RESTORE : SW_SHOW);
        SetWindowPos(h, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
        BringWindowToTop(h);
        SetForegroundWindow(h);
        SetActiveWindow(h);
        SetFocus(h);
        if (GetForegroundWindow() == h) { ok = 1; break; }
        // A synthetic Alt tap makes SetForegroundWindow succeed when the foreground lock is set.
        keybd_event(VK_MENU, 0, 0, 0);
        keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0);
        BringWindowToTop(h);
        SetForegroundWindow(h);
        SetActiveWindow(h);
        if (GetForegroundWindow() == h) { ok = 1; break; }
        if (sw) sw(h, TRUE);
        if (GetForegroundWindow() == h) { ok = 1; break; }
        Sleep(15);
    }
    if (att2) AttachThreadInput(cur_tid, tgt_tid, FALSE);
    if (att1) AttachThreadInput(cur_tid, fg_tid, FALSE);
    return ok;
}

int br_hide_console_if_owned() {
    HWND hwnd = GetConsoleWindow();
    if (!hwnd) return 0;
    DWORD pids[4];
    DWORD count = GetConsoleProcessList(pids, 4);
    if (count == 1) { ShowWindow(hwnd, SW_HIDE); return 1; }
    return 0;
}

} // extern "C"

