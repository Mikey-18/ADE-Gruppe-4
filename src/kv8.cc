// Streaming two-split baseline for the published KV8 stop updates.
#include <algorithm>
#include <array>
#include <charconv>
#include <chrono>
#include <cctype>
#include <climits>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fcntl.h>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include <unordered_map>
#include <vector>
using std::string;
using S=std::string_view;
using I=long long;

int num(S v,int at,int len) {
    if(at+len>(int)v.size())return -1;
    int number=0;
    for(int i=at;i<at+len;i++){if(v[i]<'0'||v[i]>'9')return -1;number=number*10+v[i]-'0';}
    return number;
}
int clock_s(S v) {
    if(v.size()<8||v[2]!=':'||v[5]!=':')return -1;
    int h=num(v,0,2),m=num(v,3,2),s=num(v,6,2);
    return h>=0&&m>=0&&m<60&&s>=0&&s<60?h*3600+m*60+s:-1;
}
int daynum(S d) {
    if(d.size()<10||d[4]!='-'||d[7]!='-')return INT_MIN;
    using namespace std::chrono;
    year_month_day v{year{num(d,0,4)},month{(unsigned)num(d,5,2)},day{(unsigned)num(d,8,2)}};
    return v.ok()?(int)sys_days{v}.time_since_epoch().count():INT_MIN;
}
I receipt(S row){
    if(row.size()<24||row[10]!=' '||row[4]!='-')return -1;
    int d=daynum(row),c=clock_s(row.substr(11));if(d==INT_MIN||c<0)return -1;
    size_t i=19;int frac=0,n=0;
    if(row[i]=='.'){i++;while(i<row.size()&&isdigit((unsigned char)row[i])){if(n<6)frac=frac*10+row[i]-'0';n++;i++;}while(n++<6)frac*=10;}
    if(i+6>=row.size()||(row[i]!='+'&&row[i]!='-'))return -1;
    int h=num(row,i+1,2),m=num(row,i+4,2);
    if(h<0||m<0||row[i+3]!=':'||row[i+6]!=',')return -1;
    return (I(d)*86400+c-(row[i]=='+'?1:-1)*(h*3600+m*60))*1000000+frac;
}
I planned_epoch(S date,int secs) {
    std::tm t{};t.tm_year=num(date,0,4)-1900;t.tm_mon=num(date,5,2)-1;t.tm_mday=num(date,8,2)+secs/86400;
    t.tm_hour=(secs/3600)%24;t.tm_min=(secs/60)%60;t.tm_sec=secs%60;t.tm_isdst=-1;
    return mktime(&t);
}
bool yes(S s){return s=="1"||s=="TRUE"||s=="true"||s=="J";}
struct Val{I t=-1;int v=-1;
    void add(I when,int value){if(when>t){t=when;v=value;}else if(when==t&&v!=value)v=-1;}
};
struct Stop{int lo=INT_MAX,hi=-1;I epoch=-1;string mode;Val h15,h30,actual,cancel;};
std::vector<S> split(S line){
    std::vector<S> cells;cells.reserve(90);size_t start=0;
    while(true){auto end=line.find('|',start);cells.push_back(line.substr(start,end==S::npos?S::npos:end-start));if(end==S::npos)break;start=end+1;}
    return cells;
}
const std::array<S,16> fields={"DataOwnerCode","OperationDate","LinePlanningNumber","JourneyNumber","FortifyOrderNumber",
 "UserStopOrderNumber","UserStopCode","TargetDepartureTime","ExpectedDepartureTime","RecordedDepartureTime","TripStopStatus",
 "TransportType","CancelledJourney","CancelledCall","PredictionInaccurate","JourneyStopType"};
struct Counters{I envelopes=0,rows=0,valid=0,headers=0,unsupported=0;};
void process(S text,const string& out,int part,int parts) {
    size_t lo=text.size()*part/parts, hi=text.size()*(part+1)/parts;
    auto align=[&](size_t pos){
        if(!pos||pos==text.size())return pos;
        auto nl=text.find('\n',pos);
        while(nl!=S::npos&&nl+1<text.size()){
            size_t start=nl+1;nl=text.find('\n',start);
            if(receipt(text.substr(start,std::min<size_t>(100,text.size()-start)))>=0)return start;
        }
        return text.size();
    };
    lo=align(lo);hi=align(hi);
    std::unordered_map<string,Stop> stops;stops.reserve(600000);
    std::array<int,16> cols{};cols.fill(-1);I seen=-1;bool supported=false;
    Counters counts;string lastheader;
    for(auto offset=lo;offset<hi;){
        auto e=text.find('\n',offset);if(e==S::npos)e=text.size();
        S line=text.substr(offset,e-offset);offset=e+1;if(!line.empty()&&line.back()=='\r')line.remove_suffix(1);
        if(line.empty())continue;
        if(isdigit((unsigned char)line[0])){
            I ts=receipt(line);
            if(ts>=0){seen=ts;counts.envelopes++;supported=false;continue;}
        }
        if(line.starts_with("\\L")){
            S h=line.substr(2);counts.headers++;
            if(lastheader!=h){
                lastheader=string(h);auto names=split(h);cols.fill(-1);
                for(int f=0;f<(int)fields.size();f++){
                    auto it=std::find(names.begin(),names.end(),fields[f]);if(it!=names.end())cols[f]=(int)(it-names.begin());
                }
            }
            supported=std::all_of(cols.begin(),cols.begin()+11,[](int i){return i>=0;});
            if(!supported)counts.unsupported++;
            continue;
        }
        if(line[0]=='\\'||line[0]=='"'||seen<0||!supported)continue;
        auto v=split(line);counts.rows++;
        auto at=[&](int f)->S{return cols[f]>=0&&cols[f]<(int)v.size()?v[cols[f]]:S{};};
        S date=at(1);int plan=clock_s(at(7));
        if(plan<0||date.size()!=10||at(0).empty()||at(6).empty())continue;
        counts.valid++;
        string key;key.reserve(75);
        for(int i=0;i<7;i++){if(i)key.push_back('~');key.append(at(i));}
        Stop& s=stops[key];
        if(s.lo==INT_MAX){s.epoch=planned_epoch(date,plan);s.mode=string(at(11));}
        s.lo=std::min(s.lo,plan);s.hi=std::max(s.hi,plan);
        bool cancel=yes(at(12))||yes(at(13))||at(10)=="CANCEL"||at(10)=="CANCELLED";
        s.cancel.add(seen,cancel);
        int exp=clock_s(at(8)),actual=clock_s(at(9));
        int warn=(exp<0||yes(at(14))||cancel)?-1:int(exp-plan>=300);
        if(seen<=(s.epoch-900)*1000000){s.h15.add(seen,warn);if(seen<=(s.epoch-1800)*1000000)s.h30.add(seen,warn);}
        if(at(10)=="PASSED"&&actual>=0)s.actual.add(seen,int(actual-plan>=300));
    }
    std::ofstream w(out);w<<"stop_key|mode|plan_min|plan_max|t15|w15|t30|w30|ta|actual|tc|cancelled\n";
    for(const auto &[key,s]:stops){
        w<<key<<'|'<<(s.mode.empty()?"Unknown":s.mode)<<'|'<<s.lo<<'|'<<s.hi;
        for(Val v:{s.h15,s.h30,s.actual,s.cancel})w<<'|'<<v.t<<'|'<<v.v;
        w<<'\n';
    }
    if(!w)throw std::runtime_error("Partial result write failed");
    std::cout<<counts.envelopes<<' '<<counts.headers<<' '<<counts.unsupported<<' '<<counts.rows<<' '<<counts.valid<<' '<<stops.size()<<std::endl;
}
int main(int argc,char** argv){
    if(argc!=5)return 2;
    setenv("TZ","Europe/Amsterdam",1);tzset();int fd=open(argv[1],O_RDONLY);if(fd<0)return 3;
    struct stat st{};if(fstat(fd,&st))return 3;
    void* data=mmap(nullptr,st.st_size,PROT_READ,MAP_PRIVATE,fd,0);if(data==MAP_FAILED)return 4;
    madvise(data,st.st_size,MADV_SEQUENTIAL);
    process(S((char*)data,st.st_size),argv[2],std::atoi(argv[3]),std::atoi(argv[4]));
    munmap(data,st.st_size);close(fd);
}
