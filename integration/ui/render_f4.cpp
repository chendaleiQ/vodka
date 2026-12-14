// Offline replay of ViceHook's normalized drawRect/drawText calls. DirectWrite
// runs on Windows at 96 logical DPI. There is no window or game process.
#define NOMINMAX
#include <windows.h>
#include <d2d1.h>
#include <dwrite_3.h>
#include <wincodec.h>
#include <wrl/client.h>
#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

#pragma comment(lib, "d2d1.lib")
#pragma comment(lib, "dwrite.lib")
#pragma comment(lib, "windowscodecs.lib")
#pragma comment(lib, "ole32.lib")

using Microsoft::WRL::ComPtr;
namespace fs = std::filesystem;

static void check(HRESULT hr) {
    if (FAILED(hr)) {
        std::cerr << "DirectWrite replay failed " << std::hex << hr << '\n';
        std::exit(1);
    }
}

static std::wstring utf16(const std::string& bytes) {
    int count = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, bytes.data(), int(bytes.size()), nullptr, 0);
    if (!count) throw std::runtime_error("Invalid UTF-8");
    std::wstring result(count, L' ');
    MultiByteToWideChar(CP_UTF8, 0, bytes.data(), int(bytes.size()), result.data(), count);
    return result;
}

struct Replay {
    ComPtr<ID2D1Factory> d2d;
    ComPtr<IDWriteFactory5> dw;
    ComPtr<IWICImagingFactory> wic;
    ComPtr<IDWriteFontCollection1> fallback;
    Replay() {
        check(D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED, d2d.GetAddressOf()));
        check(DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED, __uuidof(IDWriteFactory5),
                                  reinterpret_cast<IUnknown**>(dw.GetAddressOf())));
        check(CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&wic)));
        ComPtr<IDWriteFontCollection> fonts;
        check(static_cast<IDWriteFactory*>(dw.Get())->GetSystemFontCollection(&fonts));
        UINT32 index;
        BOOL installed;
        check(fonts->FindFamilyName(L"Microsoft YaHei UI", &index, &installed));
        if (installed) return;
        // Server images may lack Chinese fonts. Use the same pinned Noto Sans SC
        // as the F10 fallback in this test process only, never install a font.
        ComPtr<IDWriteFontFile> file;
        check(dw->CreateFontFileReference(fs::absolute("NotoSansSC.ttf").c_str(), nullptr, &file));
        ComPtr<IDWriteFontSetBuilder1> builder;
        check(dw->CreateFontSetBuilder(&builder));
        check(builder->AddFontFile(file.Get()));
        ComPtr<IDWriteFontSet> set;
        check(builder->CreateFontSet(&set));
        check(dw->CreateFontCollectionFromFontSet(set.Get(), &fallback));
        check(fallback->FindFamilyName(L"Noto Sans SC", &index, &installed));
        if (!installed) throw std::runtime_error("No Chinese typeface found");
        std::cout << "CJK fallback on this runner: Noto Sans SC\n";
    }

    void draw(const fs::path& path, const fs::path& out) {
        std::ifstream in(path);
        int w, h;
        if (!(in >> w >> h) || w < 640 || w > 4096 || h < 480 || h > 2160)
            throw std::runtime_error("Invalid frame dimensions");
        ComPtr<IWICBitmap> bitmap;
        check(wic->CreateBitmap(w, h, GUID_WICPixelFormat32bppPBGRA, WICBitmapCacheOnLoad, &bitmap));
        ComPtr<ID2D1RenderTarget> rt;
        auto props = D2D1::RenderTargetProperties(D2D1_RENDER_TARGET_TYPE_SOFTWARE,
            D2D1::PixelFormat(DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED), 96, 96);
        check(d2d->CreateWicBitmapRenderTarget(bitmap.Get(), props, &rt));
        rt->SetTextAntialiasMode(D2D1_TEXT_ANTIALIAS_MODE_GRAYSCALE);
        ComPtr<ID2D1SolidColorBrush> brush;
        check(rt->CreateSolidColorBrush(D2D1::ColorF(0u), &brush));
        rt->BeginDraw();
        rt->Clear(D2D1::ColorF(0x111111));
        char command;
        float x, y, a, b;
        unsigned rgba;
        int left = w, top = h, right = 0, bottom = 0;
        while (in >> command >> x >> y >> a) {
            if (command == 'R') in >> b;
            in >> rgba;
            if (!in.good()) throw std::runtime_error("Broken draw command");
            brush->SetColor(D2D1::ColorF(rgba >> 8, (rgba & 255) / 255.f));
            if (command == 'R') {
                auto r = D2D1::RectF(x*w, y*h, (x+a)*w, (y+b)*h);
                rt->FillRectangle(r, brush.Get());
                left = std::min(left, int(std::round(r.left)));
                right = std::max(right, int(std::round(r.right)));
                top = std::min(top, int(std::round(r.top)));
                bottom = std::max(bottom, int(std::round(r.bottom)));
                continue;
            }
            if (command != 'T') throw std::runtime_error("Unexpected drawing operation");
            int align;
            in >> align;
            in.get();
            std::string text;
            std::getline(in, text);
            const auto line = utf16(text);
            const float px = std::max(6.f, a*h);
            ComPtr<IDWriteTextFormat> format;
            check(dw->CreateTextFormat(L"Segoe UI", nullptr, DWRITE_FONT_WEIGHT_SEMI_BOLD, DWRITE_FONT_STYLE_NORMAL,
                                       DWRITE_FONT_STRETCH_NORMAL, px, L"en-us", &format));
            check(format->SetWordWrapping(DWRITE_WORD_WRAPPING_NO_WRAP));
            check(format->SetTextAlignment(align == 1 ? DWRITE_TEXT_ALIGNMENT_CENTER :
                                           align == 2 ? DWRITE_TEXT_ALIGNMENT_TRAILING : DWRITE_TEXT_ALIGNMENT_LEADING));
            ComPtr<IDWriteTextLayout> layout;
            check(dw->CreateTextLayout(line.data(), UINT32(line.size()), format.Get(), align==1 ? w*2.f : float(w), px*2, &layout));
            if (fallback) {
                for (UINT32 i = 0; i < line.size(); ++i) {
                    if (line[i] < 0x3000) continue;
                    check(layout->SetFontCollection(fallback.Get(), {i, 1}));
                    check(layout->SetFontFamilyName(L"Noto Sans SC", {i, 1}));
                }
            }
            rt->DrawTextLayout(D2D1::Point2F(x*w - (align ? w : 0), y*h), layout.Get(), brush.Get());
        }
        check(rt->EndDraw());
        if (right <= left || bottom <= top || left < 0 || right > w || top < 0 || bottom > h)
            throw std::runtime_error("Panel falls outside the viewport");
        WICRect clip{left, top, right-left, bottom-top};
        int count = clip.Width*clip.Height;
        std::vector<unsigned char> pixels(count*4);
        check(bitmap->CopyPixels(&clip, clip.Width*4, UINT(pixels.size()), pixels.data()));
        std::ofstream ppm(out / (path.stem().string() + ".ppm"), std::ios::binary);
        ppm << "P6\n" << clip.Width << " " << clip.Height << "\n255\n";
        for (int i=0; i<count; ++i) ppm.put(pixels[i*4+2]).put(pixels[i*4+1]).put(pixels[i*4]);
        if (!ppm.good()) throw std::runtime_error("Failed to write capture");
    }
};

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    check(CoInitializeEx(nullptr, COINIT_MULTITHREADED));
    Replay frames;
    fs::create_directories(argv[2]);
    int count = 0;
    for (const auto& file: fs::directory_iterator(argv[1])) {
        if (file.path().extension() == ".txt") {
            std::cout << file.path().filename() << std::endl;
            frames.draw(file.path(), argv[2]);
            ++count;
        }
    }
    return count ? 0 : 1;
}
