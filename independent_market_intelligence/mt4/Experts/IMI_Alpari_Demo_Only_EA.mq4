#property strict
#property version   "1.0"
#property description "IMI Alpari MT4 Demo-only single-shot executor. Disarmed by default."

// SAFETY: this EA has no Live mode and never falls back to another server.
// It requires explicit operator arming, an exact Alpari Demo server string,
// an Alpari company identity, a terminal-reported Demo account and a symbol allowlist.
// This is a single-shot manual-input adapter, not an external signal receiver.

input bool   EnableDemoOrders = false;
input string AllowedDemoServer = "Alpari-Demo";
input string AllowedSymbolsCsv = "EURUSD,GBPUSD";
input string SignalId = "";
// Both timestamps must use the broker server clock returned by TimeCurrent(), not local PC or UTC time.
input datetime SignalGeneratedAt = 0;
input datetime SignalExpiresAt = 0;
input int    MaxSignalAgeSeconds = 120;
input int    Direction = 1; // 1=BUY, -1=SELL
input double VolumeLots = 0.01;
input double StopLossPrice = 0.0;
input double TakeProfitPrice = 0.0;
input int    MaxSpreadPoints = 25;
input int    SlippagePoints = 10;
input double MaxRiskPercentOfEquity = 0.50;
// Must be explicitly configured from the actual Demo account contract; -1 blocks sending.
input double EstimatedRoundTurnCommissionPerLotAccountCurrency = -1.0;
input double EstimatedSwapReservePerLotAccountCurrency = -1.0;
input double EstimatedGapRiskReservePerLotAccountCurrency = -1.0;
input int    MagicNumber = 9821001;

bool g_attempted = false;
bool g_status_logged = false;

string UpperAscii(string value)
{
   for(int i = 0; i < StringLen(value); i++)
   {
      int ch = StringGetCharacter(value, i);
      if(ch >= 97 && ch <= 122)
         StringSetCharacter(value, i, ch - 32);
   }
   return value;
}

bool ValidSignalId(string value)
{
   int length = StringLen(value);
   if(length < 12 || length > 20)
      return false;
   for(int i = 0; i < length; i++)
   {
      int ch = StringGetCharacter(value, i);
      bool safe = ((ch >= 48 && ch <= 57) ||
                   (ch >= 65 && ch <= 90) ||
                   (ch >= 97 && ch <= 122) ||
                   ch == 45 || ch == 95);
      if(!safe)
         return false;
   }
   return true;
}

bool SymbolIsAllowlisted(string symbol)
{
   string list = "," + UpperAscii(AllowedSymbolsCsv) + ",";
   string needle = "," + UpperAscii(symbol) + ",";
   return StringFind(list, needle, 0) >= 0;
}

bool DemoIdentityIsValid()
{
   if(!IsDemo())
   {
      Print("BLOCKED: terminal account is not Demo.");
      return false;
   }
   if(StringFind(UpperAscii(AccountCompany()), "ALPARI", 0) < 0)
   {
      Print("BLOCKED: account company is not identified as Alpari.");
      return false;
   }
   if(StringLen(AllowedDemoServer) == 0 || AccountServer() != AllowedDemoServer)
   {
      Print("BLOCKED: exact AllowedDemoServer does not match terminal server.");
      return false;
   }
   return true;
}

bool ValidateOrder(double &price, int &command)
{
   if(!DemoIdentityIsValid())
      return false;
   if(!IsTradeAllowed() || !IsExpertEnabled())
   {
      Print("BLOCKED: terminal or expert trading is not allowed.");
      return false;
   }
   if(!SymbolIsAllowlisted(Symbol()))
   {
      Print("BLOCKED: chart symbol is not on the explicit allowlist.");
      return false;
   }
   if(!ValidSignalId(SignalId))
   {
      Print("BLOCKED: SignalId must be 12-20 safe characters.");
      return false;
   }
   datetime now = TimeCurrent();
   if(SignalGeneratedAt <= 0 || SignalExpiresAt <= now ||
      SignalExpiresAt <= SignalGeneratedAt || MaxSignalAgeSeconds < 1 ||
      now < SignalGeneratedAt || now - SignalGeneratedAt > MaxSignalAgeSeconds)
   {
      Print("BLOCKED: signal timestamp is missing, stale, future-dated or expired.");
      return false;
   }
   if(Direction != 1 && Direction != -1)
   {
      Print("BLOCKED: Direction must be 1 (BUY) or -1 (SELL).");
      return false;
   }
   if(MaxSpreadPoints < 1 || SlippagePoints < 0 || MagicNumber <= 0 ||
      MaxRiskPercentOfEquity <= 0 || MaxRiskPercentOfEquity > 2.0 ||
      EstimatedRoundTurnCommissionPerLotAccountCurrency < 0 ||
      EstimatedSwapReservePerLotAccountCurrency < 0 ||
      EstimatedGapRiskReservePerLotAccountCurrency < 0)
   {
      Print("BLOCKED: risk cap or explicit commission/swap reserves are missing or invalid.");
      return false;
   }

   double minLot = MarketInfo(Symbol(), MODE_MINLOT);
   double maxLot = MarketInfo(Symbol(), MODE_MAXLOT);
   double lotStep = MarketInfo(Symbol(), MODE_LOTSTEP);
   double tickValue = MarketInfo(Symbol(), MODE_TICKVALUE);
   double tickSize = MarketInfo(Symbol(), MODE_TICKSIZE);
   double point = MarketInfo(Symbol(), MODE_POINT);
   double spread = MarketInfo(Symbol(), MODE_SPREAD);
   double stopLevel = MarketInfo(Symbol(), MODE_STOPLEVEL) * point;

   if(minLot <= 0 || maxLot < minLot || lotStep <= 0 ||
      tickValue <= 0 || tickSize <= 0 || point <= 0)
   {
      Print("BLOCKED: terminal contract metadata is incomplete or invalid.");
      return false;
   }
   if(VolumeLots < minLot || VolumeLots > maxLot)
   {
      Print("BLOCKED: volume is outside terminal min/max lot limits.");
      return false;
   }
   double lotSteps = (VolumeLots - minLot) / lotStep;
   if(MathAbs(lotSteps - MathRound(lotSteps)) > 0.0000001)
   {
      Print("BLOCKED: volume does not match terminal lot step.");
      return false;
   }
   if(spread < 0 || spread > MaxSpreadPoints)
   {
      Print("BLOCKED: spread is above configured maximum.");
      return false;
   }
   if(MarketInfo(Symbol(), MODE_TRADEALLOWED) == 0)
   {
      Print("BLOCKED: symbol trading is not allowed by terminal.");
      return false;
   }

   RefreshRates();
   if(Direction == 1)
   {
      command = OP_BUY;
      price = Ask;
      if(!(StopLossPrice > 0 && StopLossPrice < price &&
           TakeProfitPrice > price &&
           price - StopLossPrice >= stopLevel &&
           TakeProfitPrice - price >= stopLevel))
      {
         Print("BLOCKED: BUY requires valid stop-loss and take-profit distances.");
         return false;
      }
   }
   else
   {
      command = OP_SELL;
      price = Bid;
      if(!(StopLossPrice > price && TakeProfitPrice > 0 &&
           TakeProfitPrice < price &&
           StopLossPrice - price >= stopLevel &&
           price - TakeProfitPrice >= stopLevel))
      {
         Print("BLOCKED: SELL requires valid stop-loss and take-profit distances.");
         return false;
      }
   }
   if(AccountFreeMarginCheck(Symbol(), command, VolumeLots) <= 0)
   {
      Print("BLOCKED: terminal free-margin check failed.");
      return false;
   }
   double stopRiskTicks = MathAbs(price - StopLossPrice) / tickSize;
   double priceRiskMoney = stopRiskTicks * tickValue * VolumeLots;
   double slippageReserveMoney = (SlippagePoints * point / tickSize) * tickValue * VolumeLots;
   double commissionReserveMoney = EstimatedRoundTurnCommissionPerLotAccountCurrency * VolumeLots;
   double swapReserveMoney = EstimatedSwapReservePerLotAccountCurrency * VolumeLots;
   double gapReserveMoney = EstimatedGapRiskReservePerLotAccountCurrency * VolumeLots;
   double totalEstimatedRisk = priceRiskMoney + slippageReserveMoney +
                               commissionReserveMoney + swapReserveMoney + gapReserveMoney;
   double riskLimitMoney = AccountEquity() * MaxRiskPercentOfEquity / 100.0;
   if(totalEstimatedRisk <= 0 || totalEstimatedRisk > riskLimitMoney)
   {
      Print("BLOCKED: estimated stop, slippage, commission, swap and gap reserves exceed risk cap.");
      return false;
   }
   return true;
}

int OnInit()
{
   g_attempted = false;
   g_status_logged = false;
   Print("IMI Alpari Demo EA initialized DISARMED. No order is sent unless explicitly armed.");
   return(INIT_SUCCEEDED);
}

void OnTick()
{
   if(!EnableDemoOrders)
   {
      if(!g_status_logged)
      {
         Print("IMI status: DISARMED; EnableDemoOrders=false.");
         g_status_logged = true;
      }
      return;
   }
   if(g_attempted)
      return;

   double price = 0.0;
   int command = -1;
   if(!ValidateOrder(price, command))
   {
      g_attempted = true;
      Print("IMI status: BLOCKED; change inputs and reinitialize EA for a new dry review.");
      return;
   }

   string lockName = "IMI_DEMO_SENT_" + SignalId;
   string claimName = "IMI_DEMO_CLAIM_" + SignalId;
   if(GlobalVariableCheck(lockName))
   {
      g_attempted = true;
      Print("BLOCKED: this SignalId was already attempted in this terminal.");
      return;
   }

   // Temporary CAS claim prevents two chart instances racing on the same SignalId.
   // A durable sent marker is written before the only OrderSend attempt.
   if(!GlobalVariableTemp(claimName) ||
      !GlobalVariableSetOnCondition(claimName, (double)TimeCurrent(), 0.0))
   {
      g_attempted = true;
      Print("BLOCKED: another EA instance owns this SignalId claim.");
      return;
   }
   if(GlobalVariableCheck(lockName) ||
      GlobalVariableSet(lockName, (double)TimeCurrent()) == 0)
   {
      g_attempted = true;
      Print("BLOCKED: durable SignalId idempotency marker could not be established.");
      return;
   }
   // The durable marker now protects retries; release the temporary race claim.
   GlobalVariableDel(claimName);
   g_attempted = true;
   ResetLastError();
   RefreshRates();
   price = (command == OP_BUY) ? Ask : Bid;
   double currentSpread = MarketInfo(Symbol(), MODE_SPREAD);
   double currentStopLevel = MarketInfo(Symbol(), MODE_STOPLEVEL) * MarketInfo(Symbol(), MODE_POINT);
   datetime preSendNow = TimeCurrent();
   double preSendTickValue = MarketInfo(Symbol(), MODE_TICKVALUE);
   double preSendTickSize = MarketInfo(Symbol(), MODE_TICKSIZE);
   double preSendPoint = MarketInfo(Symbol(), MODE_POINT);
   double preSendLotStep = MarketInfo(Symbol(), MODE_LOTSTEP);
   double preSendMinLot = MarketInfo(Symbol(), MODE_MINLOT);
   double preSendMaxLot = MarketInfo(Symbol(), MODE_MAXLOT);
   if(currentSpread < 0 || currentSpread > MaxSpreadPoints ||
      !IsTradeAllowed() || !IsExpertEnabled() || !IsDemo() ||
      AccountServer() != AllowedDemoServer ||
      StringFind(UpperAscii(AccountCompany()), "ALPARI", 0) < 0 ||
      !SymbolIsAllowlisted(Symbol()) ||
      SignalGeneratedAt <= 0 || SignalExpiresAt <= preSendNow ||
      preSendNow < SignalGeneratedAt ||
      preSendNow - SignalGeneratedAt > MaxSignalAgeSeconds ||
      preSendTickValue <= 0 || preSendTickSize <= 0 || preSendPoint <= 0 ||
      preSendLotStep <= 0 || VolumeLots < preSendMinLot || VolumeLots > preSendMaxLot ||
      MathAbs((VolumeLots - preSendMinLot) / preSendLotStep -
              MathRound((VolumeLots - preSendMinLot) / preSendLotStep)) > 0.0000001 ||
      MarketInfo(Symbol(), MODE_TRADEALLOWED) == 0 ||
      AccountFreeMarginCheck(Symbol(), command, VolumeLots) <= 0)
   {
      g_attempted = true;
      Print("BLOCKED: account, signal freshness, contract, margin or spread changed before send.");
      return;
   }
   if(command == OP_BUY &&
      !(StopLossPrice < price && TakeProfitPrice > price &&
        price - StopLossPrice >= currentStopLevel &&
        TakeProfitPrice - price >= currentStopLevel))
   {
      g_attempted = true;
      Print("BLOCKED: BUY geometry changed before send.");
      return;
   }
   if(command == OP_SELL &&
      !(StopLossPrice > price && TakeProfitPrice < price &&
        StopLossPrice - price >= currentStopLevel &&
        price - TakeProfitPrice >= currentStopLevel))
   {
      g_attempted = true;
      Print("BLOCKED: SELL geometry changed before send.");
      return;
   }
   double finalRiskTicks = MathAbs(price - StopLossPrice) / preSendTickSize;
   double finalRiskMoney = finalRiskTicks * preSendTickValue * VolumeLots +
      (SlippagePoints * preSendPoint / preSendTickSize) * preSendTickValue * VolumeLots +
      EstimatedRoundTurnCommissionPerLotAccountCurrency * VolumeLots +
      EstimatedSwapReservePerLotAccountCurrency * VolumeLots +
      EstimatedGapRiskReservePerLotAccountCurrency * VolumeLots;
   if(finalRiskMoney <= 0 || finalRiskMoney > AccountEquity() * MaxRiskPercentOfEquity / 100.0)
   {
      g_attempted = true;
      Print("BLOCKED: final pre-send risk estimate exceeds configured equity cap.");
      return;
   }
   int digits = (int)MarketInfo(Symbol(), MODE_DIGITS);
   double sl = NormalizeDouble(StopLossPrice, digits);
   double tp = NormalizeDouble(TakeProfitPrice, digits);
   string comment = "IMI-DEMO-" + SignalId;

   int ticket = OrderSend(Symbol(), command, VolumeLots, price, SlippagePoints,
                          sl, tp, comment, MagicNumber, 0, clrNONE);
   if(ticket < 0)
   {
      int errorCode = GetLastError();
      Print("DEMO SEND RESULT UNKNOWN/FAILED; no automatic retry. SignalId=",
            SignalId, " error=", errorCode);
      return;
   }
   Print("DEMO ORDER ACCEPTED BY TERMINAL. ticket=", ticket,
         " SignalId=", SignalId, " symbol=", Symbol(),
         " lots=", DoubleToString(VolumeLots, 2));
}
