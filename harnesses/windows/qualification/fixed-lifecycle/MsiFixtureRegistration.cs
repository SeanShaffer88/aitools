using System;
using System.Text.RegularExpressions;

// Pure classification of the six exact fixture product/context observations.
// No platform calls, file access, or inferred return codes.
internal static class MsiFixtureRegistration
{
    internal const string OldProduct = "{51564169-3B9C-4FD2-BE52-0B82CA68E9C4}";
    internal const string NewProduct = "{45D14AD4-8969-4DE1-8584-B0F5F7667B0E}";
    internal const uint UnknownProduct = 1605;
    internal sealed class Value
    {
        public uint Code { get; private set; }
        public string Text { get; private set; }
        public bool ValidShape { get; private set; }
        internal Value(uint code, string text, uint length, bool version)
        {
            Code=code;
            ValidShape=code==0 && text!=null && length==(uint)text.Length && length<64 &&
                Regex.IsMatch(text,version?@"\A[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,5}\z":@"\A[0-9]{1,2}\z",RegexOptions.CultureInvariant);
            Text=ValidShape?text:null;
        }
        internal bool EqualsValue(string expected)
        {
            return expected==null ? Code==UnknownProduct && Text==null && !ValidShape :
                Code==0 && ValidShape && String.Equals(Text,expected,StringComparison.Ordinal);
        }
    }
    internal sealed class Row
    {
        public string Product { get; private set; }
        public uint Context { get; private set; }
        public Value State { get; private set; }
        public Value Version { get; private set; }
        public Value Assignment { get; private set; }
        internal Row(string product,uint context,Value state,Value version,Value assignment)
        { Product=product;Context=context;State=state;Version=version;Assignment=assignment; }
    }
    internal static bool Matches(Row[] rows,bool old,bool current)
    {
        if(rows==null || rows.Length!=6 || (old&&current))return false;
        string[] products={OldProduct,NewProduct};
        uint[] contexts={2,1,4};
        for(int p=0;p<products.Length;p++)for(int c=0;c<contexts.Length;c++){
            Row row=rows[p*contexts.Length+c];
            if(row==null || row.Product!=products[p] || row.Context!=contexts[c] ||
                row.State==null || row.Version==null || row.Assignment==null)return false;
            bool present=contexts[c]==2 && (p==0?old:current);
            if(!row.State.EqualsValue(present?"5":null) ||
                !row.Version.EqualsValue(present?(p==0?"1.0.0":"2.0.0"):null) ||
                !row.Assignment.EqualsValue(present?"0":null))return false;
        }
        return true;
    }
}
