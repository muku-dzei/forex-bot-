#property strict
#property version   "0.10"
#property description "Demo-only post-release research EA. Not a profit or fill guarantee."

input string InpSymbols="EURUSD,EURGBP,USDJPY,XAUUSD,USTEC";
input string InpDeviationBySymbol="EURUSD=20;EURGBP=20;USDJPY=20;XAUUSD=50;USTEC=50";
input string InpMaxSpreadBySymbol="EURUSD=25;EURGBP=30;USDJPY=30;XAUUSD=80;USTEC=100";
input double InpRiskPercent=0.25;
input double InpDailyLossLimitPercent=1.0;
input int InpMaxConsecutiveLosses=3;
input int InpMaxOpenPositions=1;
input int InpMinDelaySeconds=30;
input int InpEventMaxAgeSeconds=900;
input int InpSourceMaxAgeSeconds=300;
input int InpMaxATRPoints=250;
input int InpATRPeriod=14;
input double InpStopATRMultiple=1.5;
input double InpRewardRisk=1.5;
input double InpEstimatedCommissionPerLot=-1.0; // Set verified round-trip account-currency commission/lot before enabling events.
input int InpSlippageBudgetPoints=20;
input double InpAbnormalSlippageMultiple=4.0;
input long InpMagic=81202610;
input bool InpResetPersistentHalt=false;

string g_symbols[];
int g_symbol_count=0;
string g_deviation_map="";
string g_spread_map="";
double g_risk_percent=0.25;
double g_daily_loss_limit_percent=1.0;
int g_max_consecutive_losses=3;
double g_day_start_equity=0.0;
string g_day_key="";
bool g_halted=false;
string g_halt_reason="";
string g_last_alert="";
bool g_calendar_available=false;
int g_journal=INVALID_HANDLE;

string Trim(string value) { StringTrimLeft(value); StringTrimRight(value); return value; }

bool ParseMapValue(const string map,const string symbol,int &result)
{
   string entries[]; int n=StringSplit(map,';',entries);
   for(int i=0;i<n;i++)
   {
      string kv[]; if(StringSplit(Trim(entries[i]),'=',kv)!=2) continue;
      if(Trim(kv[0])==symbol) { result=(int)StringToInteger(Trim(kv[1])); return result>0; }
   }
   return false;
}

bool ValidNumberText(const string value)
{
   if(StringLen(value)==0) return false;
   bool digit=false;
   for(int i=0;i<StringLen(value);i++)
   {
      ushort c=StringGetCharacter(value,i);
      if(c>='0' && c<='9') { digit=true; continue; }
      if(c=='.' || c=='-' || c=='+' || c=='e' || c=='E') continue;
      return false;
   }
   return digit;
}

datetime ParseUtc(const string input)
{
   if(StringLen(input)<20) return 0;
   string value=StringSubstr(input,0,19);
   StringReplace(value,"-","."); StringReplace(value,"T"," ");
   datetime parsed=StringToTime(value);
   if(parsed<=0) return 0;
   string zone=StringSubstr(input,19);
   if(StringLen(zone)==1 && (zone=="Z" || zone=="z")) return parsed;
   if(StringLen(zone)!=6 || (StringSubstr(zone,0,1)!="+" && StringSubstr(zone,0,1)!="-") || StringSubstr(zone,3,1)!=":") return 0;
   int hours=(int)StringToInteger(StringSubstr(zone,1,2));
   int minutes=(int)StringToInteger(StringSubstr(zone,4,2));
   if(hours>14 || minutes>59) return 0;
   int offset=hours*3600+minutes*60;
   if(StringSubstr(zone,0,1)=="+") parsed-=offset; else parsed+=offset;
   return parsed;
}

string SafeHash(const string value)
{
   ulong h=5381;
   for(int i=0;i<StringLen(value);i++) h=((h<<5)+h)+(ulong)StringGetCharacter(value,i);
   return "DNB_EVENT_"+StringFormat("%I64u",h);
}

void Log(const string kind,const string event_id,const string symbol,const string detail,
         const double requested=0.0,const double filled=0.0,const double volume=0.0,
         const double slippage_points=0.0)
{
   if(kind=="SKIP" || kind=="HALT" || kind=="ORDER_REJECT" || kind=="ORDER_CHECK_FAIL" || kind=="REQUEST_RESULT")
      g_last_alert=StringSubstr(kind+": "+detail,0,180);
   string now=TimeToString(TimeTradeServer(),TIME_DATE|TIME_SECONDS);
   PrintFormat("NEWSBOT,%s,%s,%s,%s,%s,req=%.10f,fill=%.10f,vol=%.4f,slippage_points=%.2f",
               now,kind,event_id,symbol,detail,requested,filled,volume,slippage_points);
   if(g_journal!=INVALID_HANDLE)
   {
      FileWrite(g_journal,now,kind,event_id,symbol,detail,
                DoubleToString(requested,10),DoubleToString(filled,10),
                DoubleToString(volume,4),DoubleToString(slippage_points,2));
      FileFlush(g_journal);
   }
}

string JsonEscape(string value)
{
   StringReplace(value,"\\","\\\\");
   StringReplace(value,"\"","\\\"");
   StringReplace(value,"\r"," "); StringReplace(value,"\n"," ");
   return value;
}

void PersistHalt(const string reason,const string event_id="",const string symbol="")
{
   g_halted=true; g_halt_reason=reason;
   int f=FileOpen("newsbot.halt",FILE_WRITE|FILE_TXT|FILE_COMMON);
   if(f!=INVALID_HANDLE) { FileWriteString(f,reason+"\n"); FileClose(f); }
   Log("HALT",event_id,symbol,reason);
}

bool CheckDemoAndInputs()
{
   if(AccountInfoInteger(ACCOUNT_TRADE_MODE)!=ACCOUNT_TRADE_MODE_DEMO)
   { Print("NewsBot stopped: this build runs on demo accounts only."); return false; }
   if(g_risk_percent<=0 || g_risk_percent>0.25 || g_daily_loss_limit_percent<=0 || g_daily_loss_limit_percent>1.0 ||
      g_max_consecutive_losses<1 || g_max_consecutive_losses>3 || InpMaxOpenPositions<1 ||
      InpMinDelaySeconds<30 || InpEventMaxAgeSeconds<=InpMinDelaySeconds || InpEventMaxAgeSeconds>900 ||
      InpSourceMaxAgeSeconds<=0 || InpSourceMaxAgeSeconds>300 || InpMaxATRPoints<=0 || InpATRPeriod<2 ||
      InpStopATRMultiple<=0 || InpRewardRisk<=0 || InpEstimatedCommissionPerLot<0 ||
      InpSlippageBudgetPoints<0 || InpAbnormalSlippageMultiple<=0 || InpMagic<=0)
   { Print("NewsBot stopped: risk or event inputs are outside supported demo limits. Set commission per lot from the demo account specification; use zero only if verified commission-free."); return false; }
   if(g_symbol_count<1 || g_symbol_count>5) { Print("NewsBot stopped: configure one to five symbols."); return false; }
   for(int i=0;i<g_symbol_count;i++)
   {
      g_symbols[i]=Trim(g_symbols[i]);
      int dev=0,spread=0;
      if(g_symbols[i]=="" || !ParseMapValue(g_deviation_map,g_symbols[i],dev) ||
         !ParseMapValue(g_spread_map,g_symbols[i],spread) || !SymbolSelect(g_symbols[i],true))
      { PrintFormat("NewsBot stopped: symbol or per-symbol settings invalid: %s",g_symbols[i]); return false; }
      if(!SymbolInfoInteger(g_symbols[i],SYMBOL_SELECT))
      { PrintFormat("NewsBot stopped: broker symbol unavailable: %s",g_symbols[i]); return false; }
      for(int j=0;j<i;j++) if(g_symbols[j]==g_symbols[i]) return false;
   }
   return true;
}

bool LoadConfigFile()
{
   g_deviation_map=InpDeviationBySymbol;
   g_spread_map=InpMaxSpreadBySymbol;
   g_risk_percent=InpRiskPercent;
   g_daily_loss_limit_percent=InpDailyLossLimitPercent;
   g_max_consecutive_losses=InpMaxConsecutiveLosses;
   g_symbol_count=StringSplit(InpSymbols,',',g_symbols);
   int f=FileOpen("newsbot_config.csv",FILE_READ|FILE_CSV|FILE_COMMON|FILE_ANSI,',');
   if(f==INVALID_HANDLE) return true; // EA inputs are the fallback when no dashboard config exists.
   string head=FileReadString(f);
   if(head!="kind") { FileClose(f); Print("Malformed dashboard config header."); return false; }
   FileReadString(f); FileReadString(f); FileReadString(f); FileReadString(f);
   string configured_symbols[]; string deviations=""; string spreads="";
   double risk=g_risk_percent,daily=g_daily_loss_limit_percent; int maxloss=g_max_consecutive_losses;
   while(!FileIsEnding(f))
   {
      string kind=FileReadString(f);
      if(FileIsEnding(f) && kind=="") break;
      string symbol=FileReadString(f),v1=FileReadString(f),v2=FileReadString(f),v3=FileReadString(f);
      if(kind=="global")
      {
         risk=StringToDouble(v1); daily=StringToDouble(v2); maxloss=(int)StringToInteger(v3);
      }
      else if(kind=="instrument")
      {
         if(ArraySize(configured_symbols)>=5 || (int)StringToInteger(v1)<=0 || (int)StringToInteger(v2)<=0)
         { FileClose(f); Print("Invalid dashboard instrument settings."); return false; }
         int n=ArraySize(configured_symbols); ArrayResize(configured_symbols,n+1); configured_symbols[n]=symbol;
         if(deviations!="") { deviations+=";"; spreads+=";"; }
         deviations+=symbol+"="+v1; spreads+=symbol+"="+v2;
      }
      else { FileClose(f); Print("Unknown dashboard config row."); return false; }
   }
   FileClose(f);
   if(ArraySize(configured_symbols)<1 || risk<=0 || risk>0.25 || daily<=0 || daily>1.0 || maxloss<1 || maxloss>3)
   { Print("Dashboard config exceeds demo risk limits or has no instruments."); return false; }
   g_symbol_count=ArraySize(configured_symbols); ArrayResize(g_symbols,g_symbol_count);
   for(int i=0;i<g_symbol_count;i++) g_symbols[i]=configured_symbols[i];
   g_deviation_map=deviations; g_spread_map=spreads;
   g_risk_percent=risk; g_daily_loss_limit_percent=daily; g_max_consecutive_losses=maxloss;
   return true;
}

string ConfiguredSymbolList()
{
   string result="";
   for(int i=0;i<g_symbol_count;i++) { if(i>0) result+=","; result+=g_symbols[i]; }
   return result;
}

string DayKey(datetime t)
{
   MqlDateTime d; TimeToStruct(t,d);
   return StringFormat("%04d%02d%02d",d.year,d.mon,d.day);
}

string StateKey(const string suffix)
{
   return StringFormat("DNB_%I64d_%I64d_%s",AccountInfoInteger(ACCOUNT_LOGIN),InpMagic,suffix);
}

void UpdateDayBaseline()
{
   string key=DayKey(TimeTradeServer());
   string name=StateKey("EQ_"+key);
   g_day_key=key;
   if(GlobalVariableCheck(name)) g_day_start_equity=GlobalVariableGet(name);
   else { g_day_start_equity=AccountInfoDouble(ACCOUNT_EQUITY); GlobalVariableSet(name,g_day_start_equity); }
}

int ConsecutiveLosses()
{
   string key=StateKey("LOSSES");
   return GlobalVariableCheck(key)?(int)GlobalVariableGet(key):0;
}

void SetLosses(int count) { GlobalVariableSet(StateKey("LOSSES"),(double)count); }
int RejectCount() { string key=StateKey("REJECTS"); return GlobalVariableCheck(key)?(int)GlobalVariableGet(key):0; }
void SetRejectCount(int count) { GlobalVariableSet(StateKey("REJECTS"),(double)count); }

bool IsHalted()
{
   if(g_halted) return true;
   if(FileIsExist("newsbot.halt",FILE_COMMON))
   { g_halted=true; g_halt_reason="persistent halt flag exists; operator review/reset required"; return true; }
   if(FileIsExist("newsbot.pause",FILE_COMMON))
   { g_halt_reason="persistent operator pause flag exists"; return true; }
   return false;
}

int OpenBotPositions()
{
   int n=0;
   for(int i=PositionsTotal()-1;i>=0;i--)
   {
      ulong ticket=PositionGetTicket(i);
      if(ticket>0 && PositionGetInteger(POSITION_MAGIC)==InpMagic) n++;
   }
   return n;
}

bool RiskAllows(const string event_id,const string symbol)
{
   double eq=AccountInfoDouble(ACCOUNT_EQUITY);
   if(g_day_start_equity<=0 || eq<=0) { PersistHalt("invalid equity baseline",event_id,symbol); return false; }
   double dd=(g_day_start_equity-eq)/g_day_start_equity*100.0;
   if(dd>=g_daily_loss_limit_percent) { PersistHalt(StringFormat("daily loss %.3f%% reached limit %.3f%%",dd,g_daily_loss_limit_percent),event_id,symbol); return false; }
   if(ConsecutiveLosses()>=g_max_consecutive_losses) { PersistHalt("consecutive loss limit reached",event_id,symbol); return false; }
   if(OpenBotPositions()>=InpMaxOpenPositions) return false;
   return true;
}

void EnforceRiskCircuitBreakers()
{
   if(g_halted || g_day_start_equity<=0) return;
   double equity=AccountInfoDouble(ACCOUNT_EQUITY);
   if(equity<=0) { PersistHalt("invalid current equity"); return; }
   double drawdown=(g_day_start_equity-equity)/g_day_start_equity*100.0;
   if(drawdown>=g_daily_loss_limit_percent) PersistHalt(StringFormat("daily loss %.3f%% reached limit %.3f%%",drawdown,g_daily_loss_limit_percent));
   else if(ConsecutiveLosses()>=g_max_consecutive_losses) PersistHalt("consecutive loss limit reached");
}

void LogWaitThrottled(const string key,const string event_id,const string symbol,const string detail)
{
   string global_key=SafeHash("WAIT_"+key);
   datetime now=TimeGMT();
   if(!GlobalVariableCheck(global_key) || now-GlobalVariableGet(global_key)>=30)
   { Log("WAIT",event_id,symbol,detail); GlobalVariableSet(global_key,(double)now); }
}

int VolumeDigits(const double step)
{
   for(int digits=0;digits<=8;digits++)
      if(MathAbs(NormalizeDouble(step,digits)-step)<1e-10) return digits;
   return 8;
}

double VolumeRoom(const string symbol,const int side)
{
   double limit=SymbolInfoDouble(symbol,SYMBOL_VOLUME_LIMIT);
   if(limit<=0) return SymbolInfoDouble(symbol,SYMBOL_VOLUME_MAX);
   double used=0.0;
   for(int i=PositionsTotal()-1;i>=0;i--)
   {
      ulong ticket=PositionGetTicket(i);
      if(ticket==0 || PositionGetString(POSITION_SYMBOL)!=symbol) continue;
      long type=PositionGetInteger(POSITION_TYPE);
      if((side>0 && type==POSITION_TYPE_BUY) || (side<0 && type==POSITION_TYPE_SELL)) used+=PositionGetDouble(POSITION_VOLUME);
   }
   for(int i=OrdersTotal()-1;i>=0;i--)
   {
      ulong ticket=OrderGetTicket(i);
      if(ticket==0 || OrderGetString(ORDER_SYMBOL)!=symbol) continue;
      ENUM_ORDER_TYPE type=(ENUM_ORDER_TYPE)OrderGetInteger(ORDER_TYPE);
      bool buy=(type==ORDER_TYPE_BUY_LIMIT || type==ORDER_TYPE_BUY_STOP || type==ORDER_TYPE_BUY_STOP_LIMIT);
      bool sell=(type==ORDER_TYPE_SELL_LIMIT || type==ORDER_TYPE_SELL_STOP || type==ORDER_TYPE_SELL_STOP_LIMIT);
      if((side>0 && buy) || (side<0 && sell)) used+=OrderGetDouble(ORDER_VOLUME_CURRENT);
   }
   return MathMax(0.0,limit-used);
}

bool ClosedPositionNet(const ulong position_id,const string symbol,double &net)
{
   for(int i=PositionsTotal()-1;i>=0;i--)
   {
      ulong ticket=PositionGetTicket(i);
      if(ticket>0 && PositionGetString(POSITION_SYMBOL)==symbol && PositionGetInteger(POSITION_MAGIC)==InpMagic)
         return false; // Wait until the entire EA position is closed, including partial exits.
   }
   if(!HistorySelectByPosition(position_id)) return false;
   net=0.0; bool found=false;
   for(int i=0;i<HistoryDealsTotal();i++)
   {
      ulong deal=HistoryDealGetTicket(i);
      if(deal==0 || HistoryDealGetInteger(deal,DEAL_MAGIC)!=InpMagic) continue;
      net+=HistoryDealGetDouble(deal,DEAL_PROFIT)+HistoryDealGetDouble(deal,DEAL_COMMISSION)+HistoryDealGetDouble(deal,DEAL_SWAP);
      found=true;
   }
   return found;
}

bool PriceConfirmed(const string symbol,const int side,const datetime release_server,
                    double &atr,double &entry,double &sl,double &tp,double &spread_points)
{
   MqlTick tick; if(!SymbolInfoTick(symbol,tick) || tick.ask<=tick.bid || tick.time<=0) return false;
   if(TimeTradeServer()-tick.time>30) { PersistHalt("quote data stale for more than 30 seconds", "", symbol); return false; }
   double point=SymbolInfoDouble(symbol,SYMBOL_POINT);
   double tick_size=SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_SIZE);
   if(point<=0 || tick_size<=0) return false;
   spread_points=(tick.ask-tick.bid)/point;
   int spread_limit=0; if(!ParseMapValue(g_spread_map,symbol,spread_limit) || spread_points>spread_limit) return false;
   int handle=iATR(symbol,PERIOD_M1,InpATRPeriod);
   if(handle==INVALID_HANDLE) return false;
   double values[]; ArraySetAsSeries(values,true);
   bool copied=CopyBuffer(handle,0,1,1,values)==1; IndicatorRelease(handle);
   if(!copied || values[0]<=0) return false;
   atr=values[0];
   if(atr/point>InpMaxATRPoints) return false;
   MqlRates bars[]; ArraySetAsSeries(bars,true);
   if(CopyRates(symbol,PERIOD_M1,0,3,bars)<3 || bars[1].time<=release_server) return false;
   if(side>0 && bars[1].close<=bars[2].high) return false;
   if(side<0 && bars[1].close>=bars[2].low) return false;
   entry=side>0?tick.ask:tick.bid;
   double distance=MathMax(atr*InpStopATRMultiple,SymbolInfoInteger(symbol,SYMBOL_TRADE_STOPS_LEVEL)*point+tick_size);
   sl=side>0?entry-distance:entry+distance;
   tp=side>0?entry+distance*InpRewardRisk:entry-distance*InpRewardRisk;
   int digits=(int)SymbolInfoInteger(symbol,SYMBOL_DIGITS);
   sl=NormalizeDouble(MathRound(sl/tick_size)*tick_size,digits);
   tp=NormalizeDouble(MathRound(tp/tick_size)*tick_size,digits);
   return true;
}

bool MarketOpenNow(const string symbol)
{
   MqlDateTime now; TimeToStruct(TimeTradeServer(),now);
   int current=now.hour*3600+now.min*60+now.sec;
   for(uint i=0;i<16;i++)
   {
      datetime from,to;
      if(!SymbolInfoSessionTrade(symbol,(ENUM_DAY_OF_WEEK)now.day_of_week,i,from,to)) break;
      MqlDateTime a,b; TimeToStruct(from,a); TimeToStruct(to,b);
      int start=a.hour*3600+a.min*60+a.sec, finish=b.hour*3600+b.min*60+b.sec;
      if(start==finish || (start<finish && current>=start && current<finish) ||
         (start>finish && (current>=start || current<finish))) return true;
   }
   return false;
}

bool EventSeen(const string id) { return GlobalVariableCheck(SafeHash(id)); }
void MarkEvent(const string id) { GlobalVariableSet(SafeHash(id),(double)TimeGMT()); }

bool SendEntry(const string id,const string symbol,const int side,const double entry,
               const double sl,const double tp,const double spread_points);

bool ReadAndProcessEvents()
{
   int f=FileOpen("news_events.csv",FILE_READ|FILE_CSV|FILE_COMMON|FILE_ANSI,',');
   if(f==INVALID_HANDLE)
   {
      g_calendar_available=false;
      if(g_last_alert!="SKIP: calendar file unavailable") Log("SKIP","","","calendar file unavailable");
      return false;
   }
   g_calendar_available=true;
   if(g_last_alert=="SKIP: calendar file unavailable") g_last_alert="";
   while(!FileIsEnding(f))
   {
      string id=FileReadString(f);
      if(FileIsEnding(f) && id=="") break;
      string release_text=FileReadString(f),source_updated_text=FileReadString(f),currency=FileReadString(f),impact=FileReadString(f);
      string actual_text=FileReadString(f),forecast_text=FileReadString(f),good=FileReadString(f);
      string symbol=FileReadString(f),sensitivity_text=FileReadString(f),revised_text=FileReadString(f),verified=FileReadString(f);
      if(id=="event_id") continue;
      id=Trim(id); symbol=Trim(symbol);
      string seen_key=id+release_text+symbol;
      if(id=="" || EventSeen(seen_key)) continue;
      datetime release=ParseUtc(Trim(release_text));
      datetime source_updated=ParseUtc(Trim(source_updated_text));
      datetime now=TimeGMT();
      if(release<=0 || release>now || now-release>InpEventMaxAgeSeconds)
      { if(release>0 && now-release>InpEventMaxAgeSeconds) MarkEvent(seen_key); continue; }
      if(source_updated>now) continue;
      if(source_updated<=0 || now-source_updated>InpSourceMaxAgeSeconds)
      { MarkEvent(seen_key); Log("SKIP",id,symbol,"calendar source timestamp missing or stale"); continue; }
      if(now-release<InpMinDelaySeconds) continue;
      if(Trim(impact)!="high" || (Trim(verified)!="true" && Trim(verified)!="TRUE") ||
         (Trim(revised)!="false" && Trim(revised)!="FALSE") || !ValidNumberText(Trim(actual_text)) ||
         !ValidNumberText(Trim(forecast_text))) { MarkEvent(seen_key); Log("SKIP",id,symbol,"invalid, revised, or unverified event row"); continue; }
      int found=-1; for(int i=0;i<g_symbol_count;i++) if(g_symbols[i]==symbol) found=i;
      if(found<0) { MarkEvent(seen_key); Log("SKIP",id,symbol,"instrument not configured"); continue; }
      int sensitivity=(int)StringToInteger(Trim(sensitivity_text));
      if(sensitivity!=1 && sensitivity!=-1) { MarkEvent(seen_key); Log("SKIP",id,symbol,"invalid direction mapping"); continue; }
      double delta=StringToDouble(actual_text)-StringToDouble(forecast_text);
      if(Trim(good)=="lower") delta=-delta;
      else if(Trim(good)!="higher") { MarkEvent(seen_key); Log("SKIP",id,symbol,"ambiguous indicator direction"); continue; }
      int side=delta*sensitivity>0?1:(delta*sensitivity<0?-1:0);
      if(side==0) { MarkEvent(seen_key); Log("SKIP",id,symbol,"actual equals forecast"); continue; }
      if(IsHalted()) { Log("SKIP",id,symbol,g_halt_reason); MarkEvent(seen_key); continue; }
      if(!RiskAllows(id,symbol)) continue;
      if(!MarketOpenNow(symbol)) { Log("SKIP",id,symbol,"outside broker trading session"); MarkEvent(seen_key); continue; }
      double atr=0,entry=0,sl=0,tp=0,spread=0;
      int offset=(int)(TimeTradeServer()-TimeGMT());
      if(!PriceConfirmed(symbol,side,release+offset,atr,entry,sl,tp,spread))
      { LogWaitThrottled(seen_key,id,symbol,"spread, volatility, quote, or closed-M1 confirmation gate"); continue; }
      if(!SendEntry(id,symbol,side,entry,sl,tp,spread)) MarkEvent(seen_key);
      else MarkEvent(seen_key);
   }
   FileClose(f);
   return true;
}

bool SendEntry(const string id,const string symbol,const int side,const double entry,
               const double sl,const double tp,const double spread_points)
{
   int deviation=0; if(!ParseMapValue(g_deviation_map,symbol,deviation)) return false;
   double equity=AccountInfoDouble(ACCOUNT_EQUITY);
   double point=SymbolInfoDouble(symbol,SYMBOL_POINT);
   double tick_size=SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_SIZE);
   double tick_value=SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_VALUE_LOSS);
   double volume_min=SymbolInfoDouble(symbol,SYMBOL_VOLUME_MIN);
   double volume_max=SymbolInfoDouble(symbol,SYMBOL_VOLUME_MAX);
   double volume_step=SymbolInfoDouble(symbol,SYMBOL_VOLUME_STEP);
   if(equity<=0 || point<=0 || tick_size<=0 || tick_value<=0 || volume_min<=0 || volume_max<volume_min || volume_step<=0)
   { Log("SKIP",id,symbol,"invalid broker tick or volume metadata"); return false; }
   double risk_cash=equity*g_risk_percent/100.0;
   double stop_distance=MathAbs(entry-sl);
   double per_lot=(stop_distance/tick_size)*tick_value+
                  (spread_points*point/tick_size)*tick_value+
                  (InpSlippageBudgetPoints*point/tick_size)*tick_value+InpEstimatedCommissionPerLot;
   double calc=0; ENUM_ORDER_TYPE order_type=side>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL;
   if(OrderCalcProfit(order_type,symbol,1.0,entry,sl,calc)) per_lot=MathMax(per_lot,MathAbs(calc)+InpEstimatedCommissionPerLot);
   if(per_lot<=0 || !MathIsValidNumber(per_lot)) return false;
   double room=VolumeRoom(symbol,side);
   if(room<volume_min) { Log("SKIP",id,symbol,"broker aggregate volume limit reached"); return false; }
   double raw=risk_cash/per_lot;
   double volume=MathFloor((raw+1e-12)/volume_step)*volume_step;
   int volume_digits=VolumeDigits(volume_step);
   double cap=MathMin(volume_max,room);
   volume=MathFloor((MathMin(volume,cap)+1e-12)/volume_step)*volume_step;
   volume=NormalizeDouble(volume,volume_digits);
   if(volume<volume_min) { Log("SKIP",id,symbol,"risk-sized volume below broker minimum"); return false; }
   long execution=SymbolInfoInteger(symbol,SYMBOL_TRADE_EXEMODE);
   long filling=SymbolInfoInteger(symbol,SYMBOL_FILLING_MODE);
   ENUM_ORDER_TYPE_FILLING fill=ORDER_FILLING_RETURN;
   if(execution==SYMBOL_TRADE_EXECUTION_MARKET)
   {
      if((filling&SYMBOL_FILLING_FOK)==SYMBOL_FILLING_FOK) fill=ORDER_FILLING_FOK;
      else if((filling&SYMBOL_FILLING_IOC)==SYMBOL_FILLING_IOC) fill=ORDER_FILLING_IOC;
      else { Log("SKIP",id,symbol,"no supported fill policy for Market Execution"); return false; }
   }
   else if((filling&SYMBOL_FILLING_IOC)==SYMBOL_FILLING_IOC) fill=ORDER_FILLING_IOC;
   else if((filling&SYMBOL_FILLING_FOK)==SYMBOL_FILLING_FOK) fill=ORDER_FILLING_FOK;
   MqlTradeRequest req={}; MqlTradeResult res={}; MqlTradeCheckResult check={};
   req.action=TRADE_ACTION_DEAL; req.symbol=symbol; req.magic=InpMagic; req.volume=volume;
   req.type=side>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL; req.price=entry; req.sl=sl; req.tp=tp;
   req.deviation=(ulong)deviation; req.type_filling=fill; req.type_time=ORDER_TIME_GTC;
   if(!OrderCheck(req,check) || (check.retcode!=TRADE_RETCODE_DONE && check.retcode!=TRADE_RETCODE_PLACED))
   { int rejects=RejectCount()+1; SetRejectCount(rejects); Log("ORDER_CHECK_FAIL",id,symbol,IntegerToString((int)check.retcode),entry,0,volume); if(rejects>=2) PersistHalt("repeated order checks rejected",id,symbol); return false; }
   bool sent=OrderSend(req,res);
   if(!sent || (res.retcode!=TRADE_RETCODE_DONE && res.retcode!=TRADE_RETCODE_DONE_PARTIAL && res.retcode!=TRADE_RETCODE_PLACED))
   { int rejects=RejectCount()+1; SetRejectCount(rejects); Log("ORDER_REJECT",id,symbol,IntegerToString((int)res.retcode),entry,res.price,volume); if(rejects>=2) PersistHalt("repeated broker order rejections",id,symbol); return false; }
   SetRejectCount(0);
   if(res.order>0) GlobalVariableSet("DNB_REQ_"+StringFormat("%I64u",res.order),entry);
   Log("ORDER_SENT",id,symbol,StringFormat("retcode=%d execution=%d deviation_points=%d (may be ignored under Market Execution)",(int)res.retcode,(int)execution,deviation),entry,res.price,volume);
   return true;
}

void WriteHeartbeat()
{
   int f=FileOpen("newsbot_heartbeat.json",FILE_WRITE|FILE_TXT|FILE_COMMON);
   if(f==INVALID_HANDLE) return;
   string status=IsHalted()?"halted":(FileIsExist("newsbot.pause",FILE_COMMON)?"paused":"active");
   string utc=TimeToString(TimeGMT(),TIME_DATE|TIME_SECONDS);
   StringReplace(utc,".","-"); StringReplace(utc," ","T"); utc+="Z";
   FileWriteString(f,StringFormat("{\"utc\":\"%s\",\"status\":\"%s\",\"account_mode\":\"demo\",\"day_start_equity\":%.2f,\"consecutive_losses\":%d,\"symbols\":\"%s\",\"calendar_available\":%s,\"alert\":\"%s\"}",
                                 utc,status,g_day_start_equity,ConsecutiveLosses(),ConfiguredSymbolList(),g_calendar_available?"true":"false",JsonEscape(g_last_alert)));
   FileClose(f);
}

int OnInit()
{
   if(!LoadConfigFile()) return INIT_PARAMETERS_INCORRECT;
   if(!CheckDemoAndInputs()) return INIT_FAILED;
   if(InpResetPersistentHalt)
   {
      FileDelete("newsbot.halt",FILE_COMMON);
      GlobalVariableDel(StateKey("HALT"));
      GlobalVariableDel(StateKey("REJECTS"));
      GlobalVariableDel(StateKey("LOSSES"));
      Print("Operator reset requested: persistent halt, reject count, and loss streak cleared. Confirm demo account, positions, and risk state before continuing; set this input back to false.");
   }
   g_halted=FileIsExist("newsbot.halt",FILE_COMMON);
   UpdateDayBaseline();
   g_journal=FileOpen("newsbot_journal.csv",FILE_READ|FILE_WRITE|FILE_CSV|FILE_COMMON|FILE_ANSI,',');
   if(g_journal!=INVALID_HANDLE)
   {
      if(FileSize(g_journal)==0) FileWrite(g_journal,"server_time","kind","event_id","symbol","detail","requested_price","filled_price","volume","slippage_points");
      FileSeek(g_journal,0,SEEK_END);
   }
   EventSetTimer(1);
   PrintFormat("Deriv News Bot active in DEMO mode. Risk %.2f%%, daily loss %.2f%%, symbols=%s. Deviation is in points and not a slippage guarantee.",g_risk_percent,g_daily_loss_limit_percent,ConfiguredSymbolList());
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   EventKillTimer(); if(g_journal!=INVALID_HANDLE) FileClose(g_journal);
}

void OnTimer()
{
   UpdateDayBaseline();
   EnforceRiskCircuitBreakers();
   if(!TerminalInfoInteger(TERMINAL_CONNECTED))
   { if(!g_halted) PersistHalt("MT5 terminal disconnected"); WriteHeartbeat(); return; }
   ReadAndProcessEvents();
   WriteHeartbeat();
}

void OnTick() { }

void OnTradeTransaction(const MqlTradeTransaction &trans,const MqlTradeRequest &request,const MqlTradeResult &result)
{
   if(trans.type==TRADE_TRANSACTION_REQUEST && request.magic==InpMagic)
   {
      if(result.retcode!=TRADE_RETCODE_DONE && result.retcode!=TRADE_RETCODE_DONE_PARTIAL && result.retcode!=TRADE_RETCODE_PLACED)
      {
         Log("REQUEST_RESULT",IntegerToString((long)result.request_id),request.symbol,
             StringFormat("retcode=%d; reconcile account before resuming",(int)result.retcode),request.price,result.price,request.volume);
         PersistHalt("trade server request result requires reconciliation",IntegerToString((long)result.request_id),request.symbol);
      }
      return;
   }
   if(trans.type!=TRADE_TRANSACTION_DEAL_ADD || trans.deal==0 || !HistoryDealSelect(trans.deal)) return;
   long magic=HistoryDealGetInteger(trans.deal,DEAL_MAGIC);
   if(magic!=InpMagic) return;
   string symbol=HistoryDealGetString(trans.deal,DEAL_SYMBOL);
   long entry=HistoryDealGetInteger(trans.deal,DEAL_ENTRY);
   double price=HistoryDealGetDouble(trans.deal,DEAL_PRICE);
   double volume=HistoryDealGetDouble(trans.deal,DEAL_VOLUME);
   ulong order=trans.order;
   double requested=0.0;
   string reqkey="DNB_REQ_"+StringFormat("%I64u",order);
   if(GlobalVariableCheck(reqkey)) requested=GlobalVariableGet(reqkey);
   double point=SymbolInfoDouble(symbol,SYMBOL_POINT);
   int deviation=0; ParseMapValue(g_deviation_map,symbol,deviation);
   double slip=(requested>0 && point>0)?MathAbs(price-requested)/point:0.0;
   Log((entry==DEAL_ENTRY_IN || entry==DEAL_ENTRY_INOUT)?"FILL":"CLOSE",IntegerToString((long)trans.deal),symbol,
       StringFormat("deal=%I64u commission=%.2f",trans.deal,HistoryDealGetDouble(trans.deal,DEAL_COMMISSION)),requested,price,volume,slip);
   if(requested>0 && slip>deviation*InpAbnormalSlippageMultiple)
      PersistHalt(StringFormat("abnormal slippage %.1f points exceeded configured circuit threshold",slip),IntegerToString((long)trans.deal),symbol);
   if(entry==DEAL_ENTRY_OUT || entry==DEAL_ENTRY_OUT_BY || entry==DEAL_ENTRY_INOUT)
   {
      double net=0.0; ulong position_id=(ulong)HistoryDealGetInteger(trans.deal,DEAL_POSITION_ID);
      if(ClosedPositionNet(position_id,symbol,net))
      {
         int losses=ConsecutiveLosses(); SetLosses(net<0?losses+1:(net>0?0:losses));
         if(ConsecutiveLosses()>=g_max_consecutive_losses) PersistHalt("consecutive loss limit reached",IntegerToString((long)trans.deal),symbol);
      }
   }
   if(entry==DEAL_ENTRY_IN || entry==DEAL_ENTRY_INOUT)
   {
      bool protected_position=false;
      for(int i=PositionsTotal()-1;i>=0;i--)
      {
         ulong ticket=PositionGetTicket(i);
         if(ticket==0 || PositionGetInteger(POSITION_MAGIC)!=InpMagic || PositionGetString(POSITION_SYMBOL)!=symbol) continue;
         double existing_sl=PositionGetDouble(POSITION_SL),existing_tp=PositionGetDouble(POSITION_TP);
         protected_position=(existing_sl>0.0 && existing_tp>0.0);
         break;
      }
      if(!protected_position) PersistHalt("filled position missing protective SL/TP; inspect and protect manually",IntegerToString((long)trans.deal),symbol);
   }
}
