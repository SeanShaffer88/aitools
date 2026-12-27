// Bounded offscreen D3D11 qualification fixture. No window, swapchain,
// screenshot, user process inspection, or configurable stress workload.
// stdout is an ephemeral parent handshake; never persist READY (adapter LUID).
#define NOMINMAX
#include <windows.h>
#include <d3d11.h>
#include <d3dcompiler.h>
#include <dxgi.h>
#include <wrl/client.h>
#include <chrono>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <thread>
#include <algorithm>
using Microsoft::WRL::ComPtr;
using Clock = std::chrono::steady_clock;
using namespace std::chrono_literals;
static constexpr UINT MainWidth = 1024, MainHeight = 576;
static constexpr UINT ReserveEdge = 2048;
static constexpr UINT MaxFrames = 360;
static constexpr auto ActiveTime = 12s;
static constexpr auto FrameSpacing = 33334us;

static int fail(const char* phase)
{
    std::cout << "UNAVAILABLE " << phase << std::endl;
    return 1;
}

static HRESULT target(ID3D11Device* device, UINT width, UINT height,
                      ComPtr<ID3D11Texture2D>& texture,
                      ComPtr<ID3D11RenderTargetView>& view)
{
    D3D11_TEXTURE2D_DESC desc{};
    desc.Width = width;
    desc.Height = height;
    desc.MipLevels = 1;
    desc.ArraySize = 1;
    desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    desc.SampleDesc.Count = 1;
    desc.Usage = D3D11_USAGE_DEFAULT;
    desc.BindFlags = D3D11_BIND_RENDER_TARGET;
    HRESULT hr = device->CreateTexture2D(&desc, nullptr, texture.GetAddressOf());
    if (FAILED(hr)) return hr;
    return device->CreateRenderTargetView(texture.Get(), nullptr, view.GetAddressOf());
}

static bool wait_gpu(ID3D11DeviceContext* context, ID3D11Query* query,
                     Clock::time_point deadline)
{
    // One bounded in-flight event, never submit work if completion is uncertain.
    context->End(query);
    context->Flush();
    const auto end = std::min(deadline, Clock::now() + 80ms);
    while (Clock::now() < end)
    {
        BOOL complete = FALSE;
        HRESULT hr = context->GetData(query, &complete, static_cast<UINT>(sizeof complete),
                                      D3D11_ASYNC_GETDATA_DONOTFLUSH);
        if (hr == S_OK && complete) return true;
        if (FAILED(hr)) return false;
        std::this_thread::sleep_for(1ms);
    }
    return false;
}

static void bind_target(ID3D11DeviceContext* context, ID3D11RenderTargetView* targetView,
                        UINT width, UINT height)
{
    context->OMSetRenderTargets(1, &targetView, nullptr);
    D3D11_VIEWPORT vp{};
    vp.Width = static_cast<float>(width);
    vp.Height = static_cast<float>(height);
    vp.MaxDepth = 1.0f;
    context->RSSetViewports(1, &vp);
}

int main()
{
    // Refuse a direct console/file redirect. The owning supervisor uses a
    // private anonymous stdout pipe and discards the transient LUID handshake.
    if (GetFileType(GetStdHandle(STD_OUTPUT_HANDLE)) != FILE_TYPE_PIPE)
        return fail("owned_pipe_required");
    ComPtr<ID3D11Device> device;
    ComPtr<ID3D11DeviceContext> context;
    D3D_FEATURE_LEVEL levels[] = { D3D_FEATURE_LEVEL_11_0 };
    // Hardware only. Do not silently downgrade to WARP or a software adapter.
    HRESULT hr = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, 0,
        levels, static_cast<UINT>(ARRAYSIZE(levels)), D3D11_SDK_VERSION, device.GetAddressOf(),
        nullptr, context.GetAddressOf());
    if (FAILED(hr)) return fail("hardware_device");
    ComPtr<IDXGIDevice> dxgiDevice;
    ComPtr<IDXGIAdapter> adapter;
    ComPtr<IDXGIAdapter1> adapter1;
    DXGI_ADAPTER_DESC1 adapterDesc{};
    if (FAILED(device.As(&dxgiDevice))
        || FAILED(dxgiDevice->GetAdapter(adapter.GetAddressOf()))
        || FAILED(adapter.As(&adapter1))
        || FAILED(adapter1->GetDesc1(&adapterDesc))
        || (adapterDesc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE))
        return fail("adapter_identity");

    // Explicit GPU resource allocation: 2.25 MiB primary + 16 MiB reserve,
    // one mip/array/sample each. Driver overhead is not a hard memory bound.
    ComPtr<ID3D11Texture2D> primary, reserve;
    ComPtr<ID3D11RenderTargetView> primaryView, reserveView;
    if (FAILED(target(device.Get(), MainWidth, MainHeight, primary, primaryView))
        || FAILED(target(device.Get(), ReserveEdge, ReserveEdge, reserve, reserveView)))
        return fail("bounded_target");

    constexpr char source[] =
        "float4 vs(uint i:SV_VertexID):SV_Position {"
        "float2 uv=float2((i<<1)&2,i&2);"
        "return float4(uv*float2(2,-2)+float2(-1,1),0,1);}"
        "float4 ps(float4 p:SV_Position):SV_Target {"
        "float2 v=p.xy*0.001;float t=frac(v.x*17+v.y*23);"
        "return float4(t,frac(t*t+v.y),0.2,1);}";
    ComPtr<ID3DBlob> vsCode, psCode;
    ComPtr<ID3D11VertexShader> vs;
    ComPtr<ID3D11PixelShader> ps;
    if (FAILED(D3DCompile(source, sizeof source - 1, nullptr, nullptr, nullptr,
            "vs", "vs_5_0", D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, vsCode.GetAddressOf(), nullptr))
        || FAILED(D3DCompile(source, sizeof source - 1, nullptr, nullptr, nullptr,
            "ps", "ps_5_0", D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, psCode.GetAddressOf(), nullptr))
        || FAILED(device->CreateVertexShader(vsCode->GetBufferPointer(), vsCode->GetBufferSize(),
                                            nullptr, vs.GetAddressOf()))
        || FAILED(device->CreatePixelShader(psCode->GetBufferPointer(), psCode->GetBufferSize(),
                                           nullptr, ps.GetAddressOf())))
        return fail("synthetic_shaders");

    D3D11_QUERY_DESC queryDesc{D3D11_QUERY_EVENT, 0};
    ComPtr<ID3D11Query> query;
    if (FAILED(device->CreateQuery(&queryDesc, query.GetAddressOf())))
        return fail("completion_query");

    D3D11_RASTERIZER_DESC rasterDesc{};
    rasterDesc.FillMode = D3D11_FILL_SOLID;
    rasterDesc.CullMode = D3D11_CULL_NONE;
    rasterDesc.DepthClipEnable = TRUE;
    ComPtr<ID3D11RasterizerState> raster;
    if (FAILED(device->CreateRasterizerState(&rasterDesc, raster.GetAddressOf())))
        return fail("rasterizer");
    context->RSSetState(raster.Get());
    context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    context->VSSetShader(vs.Get(), nullptr, 0);
    context->PSSetShader(ps.Get(), nullptr, 0);

    const auto deadline = Clock::now() + ActiveTime;
    // One actual draw into the reserve texture to avoid pure lazy allocation.
    bind_target(context.Get(), reserveView.Get(), ReserveEdge, ReserveEdge);
    context->Draw(3, 0);
    if (!wait_gpu(context.Get(), query.Get(), deadline)) return fail("reserve_completion");
    bind_target(context.Get(), primaryView.Get(), MainWidth, MainHeight);

    // Ephemeral handshake to the owning native runner; no raw LUID in receipt.
    std::cout << "READY " << std::hex << std::setfill('0')
              << std::setw(8) << static_cast<std::uint32_t>(adapterDesc.AdapterLuid.HighPart) << ' '
              << std::setw(8) << static_cast<std::uint32_t>(adapterDesc.AdapterLuid.LowPart)
              << std::dec << std::endl;
    UINT frames = 0;
    while (Clock::now() + 100ms < deadline && frames < MaxFrames)
    {
        const auto begin = Clock::now();
        // At most four small full-screen draws, one completed frame at a time.
        for (int i = 0; i < 4; ++i) context->Draw(3, 0);
        if (!wait_gpu(context.Get(), query.Get(), deadline))
            return fail("frame_completion");
        ++frames;
        std::this_thread::sleep_until(std::min(deadline, begin + FrameSpacing));
    }
    context->ClearState();
    std::cout << "DONE " << frames << std::endl;
    return frames > 0 ? 0 : fail("no_frames");
}
