// Standalone POSIX synthetic descriptor microbenchmark; never opens user data.
// Build: c++ -O2 -std=c++20 -Wall -Wextra -Werror synthetic_descriptor_bench.cpp -o descriptor-bench
// Run: ./descriptor-bench [--records 50000] [--trials 3] [--truncate-probe].
// Default: 256 generated records; no input paths, no user files. Linux POSIX.
#include <array>
#include <algorithm>
#include <chrono>
#include <charconv>
#include <csignal>
#include <cerrno>
#include <cstdint>
#include <cstring>
#include <cstdlib>
#include <fcntl.h>
#include <iostream>
#include <stdexcept>
#include <string>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include <vector>

namespace {
constexpr size_t maxRecords=50'000, recordBytes=512;
constexpr std::array<size_t,3> offsets{0,128,448}, lengths{64,128,64};
struct Fd {
    int n{-1};
    explicit Fd(int v=-1):n(v){if(v<0)throw std::runtime_error("descriptor open failed");}
    ~Fd(){if(n>=0)close(n);}
    Fd(const Fd&)=delete;
    Fd& operator=(const Fd&)=delete;
};
bool sameId(const struct stat& a,const struct stat& b){return a.st_dev==b.st_dev&&a.st_ino==b.st_ino;}
struct Scratch {
    char path[64]="/tmp/synthetic-library-bench-XXXXXX";
    int dir{-1};
    struct stat dirId{},fileId{};
    bool haveDir{},linked{};
    Scratch(){
        if(!mkdtemp(path))throw std::runtime_error("private temp directory failed");
        try{
            if(lstat(path,&dirId)<0||!S_ISDIR(dirId.st_mode)||dirId.st_uid!=geteuid()||(dirId.st_mode&0077))
                throw std::runtime_error("private temp directory identity failed");
            haveDir=true;
            dir=open(path,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
            struct stat opened{};
            if(dir<0||fstat(dir,&opened)<0||!sameId(opened,dirId))
                throw std::runtime_error("private temp directory open failed");
        }catch(...){cleanup();throw;}
    }
    Scratch(const Scratch&)=delete;
    Scratch& operator=(const Scratch&)=delete;
    ~Scratch(){cleanup();}
    bool fileMatches()const{
        struct stat current{};
        return dir>=0&&fstatat(dir,"fixture.bin",&current,AT_SYMLINK_NOFOLLOW)==0
            &&S_ISREG(current.st_mode)&&sameId(current,fileId);
    }
    bool dirMatches()const{
        struct stat current{};
        return haveDir&&lstat(path,&current)==0&&S_ISDIR(current.st_mode)&&sameId(current,dirId);
    }
    int writer(){
        int f=openat(dir,"fixture.bin",O_RDWR|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
        if(f<0)throw std::runtime_error("synthetic writer failed");
        if(fstat(f,&fileId)<0||!S_ISREG(fileId.st_mode)||fileId.st_nlink!=1||
           fileId.st_uid!=geteuid()||(fileId.st_mode&0077)){
            close(f);throw std::runtime_error("synthetic writer identity failed");
        }
        linked=true;return f;
    }
    int reader(int w){
        int f=openat(dir,"fixture.bin",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
        struct stat actual{},source{};
        if(f<0||fstat(f,&actual)<0||fstat(w,&source)<0||!S_ISREG(actual.st_mode)
           ||!sameId(actual,fileId)||!sameId(source,fileId)||actual.st_nlink!=1||
           actual.st_size!=source.st_size){
            if(f>=0)close(f);
            throw std::runtime_error("read-only fixture identity failed");
        }
        return f;
    }
    void unlinkFile(){
        if(!linked||!fileMatches()||unlinkat(dir,"fixture.bin",0)!=0)
            throw std::runtime_error("owned fixture unlink failed");
        linked=false;
    }
    void removeDir(){
        if(linked||!dirMatches()||rmdir(path)!=0)
            throw std::runtime_error("owned directory cleanup failed");
        haveDir=false;close(dir);dir=-1;
    }
    void cleanup()noexcept{
        if(linked&&fileMatches())unlinkat(dir,"fixture.bin",0);
        if(dir>=0){close(dir);dir=-1;}
        if(dirMatches())rmdir(path);
    }
};
struct Mapping {
    void* p;size_t len;
    Mapping(int fd,off_t offset,size_t n):p(mmap(nullptr,n,PROT_READ,MAP_PRIVATE,fd,offset)),len(n){
        if(p==MAP_FAILED)throw std::runtime_error("mmap failed");
    }
    ~Mapping(){munmap(p,len);}
    const uint8_t* bytes()const{return static_cast<const uint8_t*>(p);}
    Mapping(const Mapping&)=delete;
    Mapping& operator=(const Mapping&)=delete;
};
void writeAll(int f,const uint8_t* b,size_t n){
    while(n){auto w=write(f,b,n);if(w<0&&errno==EINTR)continue;if(w<=0)throw std::runtime_error("synthetic write failed");b+=w;n-=static_cast<size_t>(w);}
}
void preadExact(int f,uint64_t offset,uint8_t* b,size_t n){
    while(n){auto r=pread(f,b,n,static_cast<off_t>(offset));if(r<0&&errno==EINTR)continue;if(r<=0)throw std::runtime_error("truncated synthetic fixture");offset+=r;b+=r;n-=static_cast<size_t>(r);}
}
uint64_t checksum(uint64_t h,const uint8_t* data,size_t n){
    for(size_t j=0;j<n;++j){h^=data[j];h*=1099511628211ULL;}return h;
}
void checkRegion(int fd,size_t base){
    auto flags=fcntl(fd,F_GETFL);
    struct stat st{};
    if(flags<0||(flags&O_ACCMODE)!=O_RDONLY||fstat(fd,&st)<0||!S_ISREG(st.st_mode)
       ||st.st_nlink!=0||st.st_size<0||base>static_cast<uint64_t>(st.st_size)
       ||recordBytes>static_cast<uint64_t>(st.st_size)-base)
        throw std::runtime_error("region invalid");
}
enum class Mode { preadOnce,mmapOnce,preadRegion,mmapRegion };
const char* name(Mode m){
    switch(m){case Mode::preadOnce:return "pread_shared_fd";
              case Mode::mmapOnce:return "mmap_whole_owned_fixture";
              case Mode::preadRegion:return "pread_dup_stat_per_record";
              case Mode::mmapRegion:return "mmap_dup_stat_map_per_record";}
    return "?";
}
uint64_t measure(Mode m,int fd,long page,size_t count){
    const size_t fileBytes=count*recordBytes;
    uint64_t h=1469598103934665603ULL;std::array<uint8_t,128> b{};
    if(m==Mode::mmapOnce){
        Mapping map(fd,0,fileBytes);
        for(size_t i=0;i<count;++i)for(size_t j=0;j<offsets.size();++j){
            std::memcpy(b.data(),map.bytes()+i*recordBytes+offsets[j],lengths[j]);h=checksum(h,b.data(),lengths[j]);
        }
        return h;
    }
    for(size_t i=0;i<count;++i){
        size_t base=i*recordBytes;
        if(m==Mode::preadOnce){
            for(size_t j=0;j<offsets.size();++j){preadExact(fd,base+offsets[j],b.data(),lengths[j]);h=checksum(h,b.data(),lengths[j]);}
        }else{
            Fd owned(fcntl(fd,F_DUPFD_CLOEXEC,0));checkRegion(owned.n,base);
            if(m==Mode::preadRegion){
                for(size_t j=0;j<offsets.size();++j){preadExact(owned.n,base+offsets[j],b.data(),lengths[j]);h=checksum(h,b.data(),lengths[j]);}
            }else{
                const auto p=static_cast<size_t>(page);
                const auto aligned=base-base%p,delta=base-aligned;
                Mapping map(owned.n,static_cast<off_t>(aligned),delta+recordBytes);
                for(size_t j=0;j<offsets.size();++j){std::memcpy(b.data(),map.bytes()+delta+offsets[j],lengths[j]);h=checksum(h,b.data(),lengths[j]);}
            }
        }
    }
    return h;
}
double ms(timeval v){return v.tv_sec*1000.0+v.tv_usec/1000.0;}
void truncationProbe(){
    // Explicit opt-in only; child-owned tiny fixture, no crash reporter/core.
    auto pid=fork();if(pid<0)throw std::runtime_error("truncate probe unavailable");
    if(pid==0){
        struct rlimit core{0,0},actual{};
        if(setrlimit(RLIMIT_CORE,&core)!=0||getrlimit(RLIMIT_CORE,&actual)!=0||
           actual.rlim_cur!=0||actual.rlim_max!=0||prctl(PR_SET_DUMPABLE,0,0,0,0)!=0||
           prctl(PR_GET_DUMPABLE,0,0,0,0)!=0)_exit(89);
        try{
            Scratch scratch;Fd w(scratch.writer());
            if(ftruncate(w.n,4096)<0)throw std::runtime_error("probe size");
            Fd r(scratch.reader(w.n));scratch.unlinkFile();scratch.removeDir();
            Mapping map(r.n,0,4096);
            if(ftruncate(w.n,0)<0)_exit(92);
            uint8_t tmp=0;if(pread(r.n,&tmp,1,0)!=0)_exit(93);
            volatile uint8_t x=*reinterpret_cast<const volatile uint8_t*>(map.bytes());
            (void)x;_exit(94);
        }catch(...){_exit(95);}
    }
    int status=0;pid_t got;
    do{got=waitpid(pid,&status,0);}while(got<0&&errno==EINTR);
    if(got!=pid)throw std::runtime_error("waitpid");
    if(WIFSIGNALED(status)){
        auto sig=WTERMSIG(status);
        std::cout<<"truncate_probe_child_signal="<<sig<<" SIGBUS_expected="<<SIGBUS<<"\n";
        if(sig!=SIGBUS)throw std::runtime_error("unexpected child signal");
    }else{
        std::cout<<"truncate_probe_exit="<<WEXITSTATUS(status)<<" (not confirmed)\n";
        throw std::runtime_error("truncation probe did not confirm");
    }

}
}
struct UsageError:std::runtime_error{using std::runtime_error::runtime_error;};
constexpr const char* usage="usage: descriptor-bench [--records 1..50000] [--trials 1..5] [--truncate-probe]";
int main(int argc,char** argv){
 try{
    bool probe=false,recordsGiven=false,trialsGiven=false;size_t count=256;int trials=3;
    if(argc==2&&std::string(argv[1])=="--help"){std::cout<<usage<<"\n";return 0;}
    auto number=[](const char* arg,size_t limit){
        size_t v=0;const char* end=arg+std::strlen(arg);
        auto [p,e]=std::from_chars(arg,end,v);
        if(e!=std::errc{}||p!=end||v==0||v>limit)throw UsageError("numeric argument out of range");
        return v;
    };
    for(int i=1;i<argc;++i){
        std::string arg=argv[i];
        if(arg=="--truncate-probe"&&!probe)probe=true;
        else if(arg=="--records"&&!recordsGiven&&i+1<argc){count=number(argv[++i],maxRecords);recordsGiven=true;}
        else if(arg=="--trials"&&!trialsGiven&&i+1<argc){trials=static_cast<int>(number(argv[++i],5));trialsGiven=true;}
        else throw UsageError(usage);
    }
    const size_t fileBytes=count*recordBytes;
    Scratch scratch;
    int ro=-1;
    uint64_t expected=1469598103934665603ULL;
    {
        Fd w(scratch.writer());std::array<uint8_t,recordBytes> rec{};
        for(size_t i=0;i<count;++i){
            for(size_t j=0;j<rec.size();++j)rec[j]=static_cast<uint8_t>((i*29+j*17+(i>>8))&255);
            for(size_t j=0;j<offsets.size();++j)expected=checksum(expected,rec.data()+offsets[j],lengths[j]);
            writeAll(w.n,rec.data(),rec.size());
        }
        if(fsync(w.n)<0)throw std::runtime_error("fsync");
        ro=scratch.reader(w.n);
        try{scratch.unlinkFile();scratch.removeDir();}
        catch(...){close(ro);throw;}
    } // Writer closed, read-only unlinked fixture remains.
    Fd f(ro);struct stat finalStat{};
    if(fstat(f.n,&finalStat)<0||!S_ISREG(finalStat.st_mode)||finalStat.st_nlink!=0||
       finalStat.st_size!=static_cast<off_t>(fileBytes))
        throw std::runtime_error("final owned fixture identity/size failed");
    const long page=sysconf(_SC_PAGESIZE);
    if(page<=0)throw std::runtime_error("page size");
    std::cout<<"records="<<count<<" file_bytes="<<fileBytes<<" requested_bytes_per_trial="<<count*256
             <<" reads_per_record=3 page_size="<<page<<" warm_cache_only=true\n";
    std::cout<<"trial,mode,wall_ms,user_ms,system_ms,minor_faults,major_faults,rss_peak_kib,checksum\n";
    std::array<Mode,4> modes{Mode::preadOnce,Mode::mmapOnce,Mode::preadRegion,Mode::mmapRegion};
    std::array<std::vector<double>,4> timings{};
    for(int trial=0;trial<trials;++trial){
        for(size_t j=0;j<modes.size();++j){
            auto index=(j+trial)%modes.size();auto mode=modes[index];
            rusage a{},b{};if(getrusage(RUSAGE_SELF,&a)!=0)throw std::runtime_error("getrusage");
            auto start=std::chrono::steady_clock::now();
            auto h=measure(mode,f.n,page,count);
            auto elapsed=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
            if(getrusage(RUSAGE_SELF,&b)!=0)throw std::runtime_error("getrusage");
            if(h!=expected)throw std::runtime_error("generated checksum mismatch");
            timings[index].push_back(elapsed);
            std::cout<<trial+1<<","<<name(mode)<<","<<elapsed<<","<<ms(b.ru_utime)-ms(a.ru_utime)<<","
                     <<ms(b.ru_stime)-ms(a.ru_stime)<<","<<b.ru_minflt-a.ru_minflt<<","
                     <<b.ru_majflt-a.ru_majflt<<","<<b.ru_maxrss<<","<<h<<"\n";
        }
    }
    for(size_t i=0;i<modes.size();++i){auto v=timings[i];std::sort(v.begin(),v.end());auto med=(v[(v.size()-1)/2]+v[v.size()/2])/2;std::cout<<"median_ms,"<<name(modes[i])<<","<<med<<",min,"<<v.front()<<",max,"<<v.back()<<"\n";}
    if(probe)truncationProbe();
    return 0;
 }catch(const UsageError& e){std::cerr<<"FAIL: "<<e.what()<<"\n";return 2;}
 catch(const std::exception& e){std::cerr<<"FAIL: "<<e.what()<<"\n";return 1;}
}
