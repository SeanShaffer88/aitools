#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <commctrl.h>
#include <shellapi.h>
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <fcntl.h>
#include <io.h>
#include <string>
#include <vector>

struct Record {
 unsigned id=0; bool ascending=true; LONGLONG notify=0, sort_end=0, paint_begin=0, paint_end=0;
 LPARAM first=0;
};
static HWND main_window=nullptr, list_window=nullptr;
static HFONT row_font=nullptr;
static bool ascending=true;
static std::vector<Record> records;
static std::wstring trace_path;
static bool trace_ok=false;
static LONGLONG qpc(){LARGE_INTEGER v{};QueryPerformanceCounter(&v);return v.QuadPart;}
static std::wstring label(int n){wchar_t buf[48]{};swprintf_s(buf,L"Synthetic sort probe %05d",n);return buf;}
static int compare_rank(LPARAM a,LPARAM b,bool asc){
 if(a==b)return 0;
 return (a<b)==asc?-1:1;
}
static int CALLBACK native_compare(LPARAM a,LPARAM b,LPARAM direction){return compare_rank(a,b,direction!=0);}
static LPARAM first_rank(){
 LVITEMW item{};item.mask=LVIF_PARAM;item.iItem=0;
 return SendMessageW(list_window,LVM_GETITEMW,0,reinterpret_cast<LPARAM>(&item))?item.lParam:0;
}
static bool self_test(){
 if(label(1)!=L"Synthetic sort probe 00001"||label(1000)!=L"Synthetic sort probe 01000")return false;
 std::vector<LPARAM> v;for(int i=1000;i>=1;--i)v.push_back(i);
 std::sort(v.begin(),v.end(),[](LPARAM a,LPARAM b){return compare_rank(a,b,true)<0;});
 for(int i=0;i<1000;++i)if(v[i]!=i+1)return false;
 std::sort(v.begin(),v.end(),[](LPARAM a,LPARAM b){return compare_rank(a,b,false)<0;});
 for(int i=0;i<1000;++i)if(v[i]!=1000-i)return false;
 return compare_rank(1,1,true)==0;
}
static LRESULT CALLBACK list_proc(HWND h,UINT m,WPARAM w,LPARAM l,UINT_PTR,DWORD_PTR){
 if(m==WM_PAINT&&!records.empty()&&records.back().paint_end==0){
  const size_t ix=records.size()-1;const auto begin=qpc();
  const auto result=DefSubclassProc(h,m,w,l);
  const auto end=qpc();
  if(ix<records.size()&&records[ix].paint_end==0){records[ix].paint_begin=begin;records[ix].paint_end=end;}
  return result;
 }
 return DefSubclassProc(h,m,w,l);
}
static bool write_trace(){
 // CREATE_NEW prevents overwriting any existing result path.
 HANDLE f=CreateFileW(trace_path.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
 if(f==INVALID_HANDLE_VALUE)return false;
 LARGE_INTEGER freq{};QueryPerformanceFrequency(&freq);
 std::string text="run,ascending,notify_qpc,sort_end_qpc,paint_begin_qpc,paint_end_qpc,first_rank,qpc_frequency\r\n";
 for(const auto&r:records){
  char line[256]{};
  const auto n=sprintf_s(line,"%u,%u,%lld,%lld,%lld,%lld,%lld,%lld\r\n",r.id,r.ascending?1u:0u,
      r.notify,r.sort_end,r.paint_begin,r.paint_end,static_cast<long long>(r.first),freq.QuadPart);
  if(n<=0){CloseHandle(f);return false;}
  text.append(line,static_cast<size_t>(n));
 }
 DWORD written=0;const bool ok=WriteFile(f,text.data(),static_cast<DWORD>(text.size()),&written,nullptr)&&written==text.size();
 CloseHandle(f);return ok;
}
static LRESULT CALLBACK window_proc(HWND h,UINT m,WPARAM w,LPARAM l){
 switch(m){
 case WM_CREATE:{
  main_window=h;RECT r{};GetClientRect(h,&r);
  list_window=CreateWindowExW(WS_EX_CLIENTEDGE,WC_LISTVIEWW,L"",WS_CHILD|WS_VISIBLE|LVS_REPORT|LVS_SHOWSELALWAYS,
    8,8,r.right-16,r.bottom-16,h,reinterpret_cast<HMENU>(100),GetModuleHandleW(nullptr),nullptr);
  if(!list_window)return -1;
  ListView_SetExtendedListViewStyle(list_window,LVS_EX_FULLROWSELECT|LVS_EX_DOUBLEBUFFER);
  row_font=CreateFontW(-MulDiv(9,GetDpiForWindow(h),72),0,0,0,FW_NORMAL,FALSE,FALSE,FALSE,DEFAULT_CHARSET,
    OUT_DEFAULT_PRECIS,CLIP_DEFAULT_PRECIS,CLEARTYPE_QUALITY,DEFAULT_PITCH,L"Segoe UI");
  if(!row_font)return -1;
  SendMessageW(list_window,WM_SETFONT,reinterpret_cast<WPARAM>(row_font),FALSE);
  SendMessageW(list_window,WM_SETREDRAW,FALSE,0);
  LVCOLUMNW col{};col.mask=LVCF_TEXT|LVCF_WIDTH;col.pszText=const_cast<wchar_t*>(L"Synthetic name");col.cx=900;
  if(ListView_InsertColumn(list_window,0,&col)==-1)return -1;
  for(int i=1;i<=1000;++i){
   auto s=label(i);LVITEMW item{};item.mask=LVIF_TEXT|LVIF_PARAM;item.iItem=i-1;item.pszText=s.data();item.lParam=i;
   if(ListView_InsertItem(list_window,&item)==-1)return -1;
  }
  SendMessageW(list_window,WM_SETREDRAW,TRUE,0);
  if(!SetWindowSubclass(list_window,list_proc,1,0))return -1;
  return 0;
 }
 case WM_SIZE:
  if(list_window){RECT r{};GetClientRect(h,&r);MoveWindow(list_window,8,8,std::max(1L,r.right-16),std::max(1L,r.bottom-16),TRUE);}
  return 0;
 case WM_NOTIFY:
  if(l){
   auto* hdr=reinterpret_cast<NMHDR*>(l);
   if(hdr->hwndFrom!=list_window)return 0;
   if(hdr->code==LVN_ITEMCHANGING){
    auto* change=reinterpret_cast<NMLISTVIEW*>(l);
    // Synthetic control has no selection/focus-state animations.
    if((change->uChanged&LVIF_STATE)&&(change->uNewState&(LVIS_SELECTED|LVIS_FOCUSED)))return TRUE;
   }
   if(hdr->code==LVN_COLUMNCLICK){
    auto* note=reinterpret_cast<NMLISTVIEW*>(l);
    if(note->iSubItem!=0||records.size()>=100)return 0;
    ascending=!ascending;
    records.push_back({static_cast<unsigned>(records.size()+1),ascending,qpc(),0,0,0,0});
    if(!SendMessageW(list_window,LVM_SORTITEMS,ascending?1:0,reinterpret_cast<LPARAM>(native_compare))){PostMessageW(h,WM_CLOSE,0,0);return 0;}
    records.back().sort_end=qpc();records.back().first=first_rank();
    // Keep top row visible; do not force the paint to run now, preserving native message scheduling.
    InvalidateRect(list_window,nullptr,FALSE);
    return 0;
   }
  }
  return 0;
 case WM_CLOSE:
  DestroyWindow(h);return 0;
 case WM_DESTROY:
  if(list_window)RemoveWindowSubclass(list_window,list_proc,1);
  if(row_font)DeleteObject(row_font);
  trace_ok=write_trace();PostQuitMessage(trace_ok?0:2);return 0;
 default:return DefWindowProcW(h,m,w,l);
 }
}
int WINAPI wWinMain(HINSTANCE instance,HINSTANCE,LPWSTR,int show){
 int argc=0;LPWSTR* argv=CommandLineToArgvW(GetCommandLineW(),&argc);
 if(!argv)return 2;
 if(argc==2&&wcscmp(argv[1],L"--self-test")==0){LocalFree(argv);return self_test()?0:1;}
 if(argc!=4||wcscmp(argv[1],L"--use-disposable-desktop")!=0||wcscmp(argv[2],L"--fixture")!=0){LocalFree(argv);return 2;}
 trace_path=argv[3];LocalFree(argv);
 if(trace_path.size()<4||trace_path[1]!=L':'||(trace_path[2]!=L'\\'&&trace_path[2]!=L'/')||
    !((trace_path[0]>=L'A'&&trace_path[0]<=L'Z')||(trace_path[0]>=L'a'&&trace_path[0]<=L'z'))||
    GetFileAttributesW(trace_path.c_str())!=INVALID_FILE_ATTRIBUTES)return 2;
 if(!SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2))return 2;
 INITCOMMONCONTROLSEX init{sizeof(init),ICC_LISTVIEW_CLASSES};if(!InitCommonControlsEx(&init))return 2;
 WNDCLASSEXW wc{};wc.cbSize=sizeof(wc);wc.lpfnWndProc=window_proc;wc.hInstance=instance;wc.hCursor=LoadCursorW(nullptr,IDC_ARROW);
 wc.hbrBackground=reinterpret_cast<HBRUSH>(COLOR_WINDOW+1);wc.lpszClassName=L"NativeListTimingControl";
 if(!RegisterClassExW(&wc))return 2;
 records.reserve(100);
 RECT work{};if(!SystemParametersInfoW(SPI_GETWORKAREA,0,&work,0))return 2;
 int width=1260,height=800;
 if(work.right-work.left<width||work.bottom-work.top<height)return 2;
 HWND h=CreateWindowExW(0,wc.lpszClassName,L"Native list timing control",WS_OVERLAPPEDWINDOW,
   work.left+(work.right-work.left-width)/2,work.top+(work.bottom-work.top-height)/2,width,height,
   nullptr,nullptr,instance,nullptr);
 if(!h)return 2;
 ShowWindow(h,show);UpdateWindow(h);
 MSG msg{};int result;while((result=GetMessageW(&msg,nullptr,0,0))>0){TranslateMessage(&msg);DispatchMessageW(&msg);}
 return result<0?2:static_cast<int>(msg.wParam);
}
