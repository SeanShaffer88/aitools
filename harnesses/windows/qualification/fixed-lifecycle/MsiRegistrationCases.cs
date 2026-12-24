using System;
using R=MsiFixtureRegistration;

// Data-only admission/classification scenarios. Not linked with native recorder.
internal static class MsiRegistrationCases
{
    private static R.Value V(string text,bool version=false,uint code=0,uint? length=null)
    { return new R.Value(code,text,length??(uint)(text==null?0:text.Length),version); }
    private static R.Row Row(string product,uint context,bool present,string version)
    {
        return new R.Row(product,context,present?V("5"):V(null,false,1605),
            present?V(version,true):V(null,true,1605),present?V("0"):V(null,false,1605));
    }
    private static R.Row[] Rows(bool old,bool current)
    {
        return new[]{Row(R.OldProduct,2,old,"1.0.0"),Row(R.OldProduct,1,false,null),Row(R.OldProduct,4,false,null),
            Row(R.NewProduct,2,current,"2.0.0"),Row(R.NewProduct,1,false,null),Row(R.NewProduct,4,false,null)};
    }
    private static int count;
    private static void Check(bool expected,R.Row[] rows,bool old,bool current)
    {
        count++;
        if(R.Matches(rows,old,current)!=expected)throw new Exception("Fixture case "+count+" failed");
    }
    private static void Main()
    {
        Check(true,Rows(false,false),false,false);
        Check(true,Rows(true,false),true,false);
        Check(true,Rows(false,true),false,true);
        Check(false,Rows(false,false),true,false);
        Check(false,Rows(true,false),false,false);
        Check(false,Rows(true,false),false,true);
        Check(false,Rows(true,true),true,true);
        Check(false,null,false,false);
        Check(false,new R.Row[5],false,false);
        var rows=Rows(true,false);
        rows[0]=new R.Row(R.OldProduct,2,V("1"),V("1.0.0",true),V("0"));
        Check(false,rows,true,false); // advertised
        rows=Rows(true,false); rows[0]=Row(R.OldProduct,2,true,"3.0.0");
        Check(false,rows,true,false);
        rows=Rows(true,false); rows[0]=new R.Row(R.OldProduct,2,V("5"),V("1.0.0",true),V("1"));
        Check(false,rows,true,false);
        rows=Rows(true,false); rows[0]=new R.Row(R.OldProduct,2,V("5",false,0,9),V("1.0.0",true),V("0"));
        Check(false,rows,true,false);
        rows=Rows(false,false); rows[1]=new R.Row(R.OldProduct,1,V(null,false,5),V(null,true,1605),V(null,false,1605));
        Check(false,rows,false,false); // access denied is not absent
        rows=Rows(false,false); rows[2]=new R.Row(R.OldProduct,4,V(null,false,1605),V(null,true,1608),V(null,false,1605));
        Check(false,rows,false,false); // unknown property is not absent
        rows=Rows(true,false); rows[1]=Row(R.OldProduct,1,true,"1.0.0");
        Check(false,rows,true,false);
        rows=Rows(false,false); rows[2]=rows[1];
        Check(false,rows,false,false);
        rows=Rows(false,false); rows[5]=null;
        Check(false,rows,false,false);
        rows=Rows(false,true);rows[3]=Row("unexpected",2,true,"2.0.0");
        Check(false,rows,false,true);
        rows=Rows(false,false); rows[4]=new R.Row(R.NewProduct,1,V("invalid"),V(null,true,1605),V(null,false,1605));
        Check(false,rows,false,false); // successful invalid value is not absent
        Console.WriteLine("MSI registration classification: "+count+" data-only cases passed");
    }
}
