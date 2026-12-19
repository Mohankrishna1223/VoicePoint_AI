using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;

namespace Meo {
    internal static class Commands {
        public static readonly Dictionary<string,string> Keys = new Dictionary<string,string> {
            {"new tab","^t"},{"open new tab","^t"},{"open a new tab","^t"},{"create a new tab","^t"},{"create new tab","^t"},
            {"close tab","^w"},{"close this tab","^w"},{"close current tab","^w"},{"close the current tab","^w"},{"close the tab","^w"},
            {"reopen tab","^+t"},{"restore tab","^+t"},{"reopen closed tab","^+t"},
            {"next tab","^{TAB}"},{"previous tab","^+{TAB}"},{"last tab","^9"},{"first tab","^1"},
            {"go back","%{LEFT}"},{"back","%{LEFT}"},{"go forward","%{RIGHT}"},{"forward","%{RIGHT}"},
            {"refresh","^r"},{"reload","^r"},{"zoom in","^{ADD}"},{"zoom out","^{SUBTRACT}"},{"reset zoom","^0"},
            {"address bar","^l"},{"focus address bar","^l"},{"find","^f"},{"full screen","{F11}"},
            {"scroll to top","^{HOME}"},{"scroll to bottom","^{END}"},{"page up","{PGUP}"},{"page down","{PGDN}"},
            {"copy","^c"},{"paste","^v"},{"cut","^x"},{"select all","^a"},{"undo","^z"},{"redo","^y"},
            {"select word","^+{RIGHT}"},{"select line","{HOME}+{END}"},{"delete word","^{BACKSPACE}"},
            {"press enter","{ENTER}"},{"enter","{ENTER}"},{"press escape","{ESC}"},{"escape","{ESC}"},
            {"press tab","{TAB}"},{"press shift tab","+{TAB}"},{"press backspace","{BACKSPACE}"},
            {"press space"," "},{"press space bar"," "},{"press delete","{DELETE}"},{"press home","{HOME}"},
            {"press end","{END}"},{"press left","{LEFT}"},{"press right","{RIGHT}"},{"press up","{UP}"},
            {"press down","{DOWN}"},{"press control a","^a"},{"press control c","^c"},{"press control v","^v"},
            {"press control f","^f"},{"press control l","^l"},{"press control r","^r"},{"press control x","^x"},
            {"press control shift t","^+t"},{"press control tab","^{TAB}"},{"press control shift tab","^+{TAB}"},
            {"press control t","^t"},{"press control w","^w"},{"press control z","^z"}
        };
        public static readonly Dictionary<string,string> Sites = new Dictionary<string,string> {
            {"youtube","youtube.com"},{"google","google.com"},{"gmail","mail.google.com"},
            {"github","github.com"},{"wikipedia","wikipedia.org"},{"googlemaps","maps.google.com"},
            {"maps","maps.google.com"},{"chatgpt","chatgpt.com"},{"openai","openai.com"},
            {"amazon","amazon.in"},{"netflix","netflix.com"},{"whatsapp","web.whatsapp.com"},{"what'sapp","web.whatsapp.com"},
            {"instagram","instagram.com"},{"linkedin","linkedin.com"},{"reddit","reddit.com"},
            {"googledrive","drive.google.com"},{"googlemeet","meet.google.com"},{"spotify","open.spotify.com"},
            {"facebook","facebook.com"},{"stackoverflow","stackoverflow.com"},{"twitter","x.com"}
        };
        public static readonly string[] Mouse = {
            "click","left click","right click","double click","scroll down","scroll up",
            "move left","move right","move up","move down","move to center","center mouse",
            "move mouse left","move mouse right","move mouse up","move mouse down",
            "drag left","drag right","drag up","drag down"
        };
        public static readonly string[] Prefixes = {
            "switch to tab","switch to","go to tab","open tab","close tab","close","open",
            "go to","visit","search for","search","type","click on","click","find","move","drag","scroll"
        };
        static readonly string[] Numbers = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".Split();
        static readonly string[] Ordinals = "zeroth first second third fourth fifth sixth seventh eighth ninth tenth".Split();
        public static string Clean(string words) {
            return Regex.Replace(words.Trim().TrimEnd('.',',','?','!'),@"\s+"," ").ToLowerInvariant();
        }
        public static int Number(string word) {
            int n;
            if (int.TryParse(word,out n)) return n;
            if (word=="to" || word=="too") return 2;
            if (word=="for") return 4;
            if (word=="won") return 1;
            return Math.Max(Array.IndexOf(Numbers,word),Array.IndexOf(Ordinals,word));
        }
        public static string Domain(string words) {
            string value = Clean(words);
            if (value.StartsWith("website ")) value=value.Substring(8);
            value=Regex.Replace(value,@"\bdot\b",".");
            value=Regex.Replace(value,@"\b(dash|hyphen)\b","-").Replace(" ","");
            string site;
            if (Sites.TryGetValue(value,out site)) value=site;
            if (!value.Contains(".")) value+=".com";
            if (value.Length>253 || !Regex.IsMatch(value,@"^([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$"))
                throw new ArgumentException("Please say a website name or domain.");
            return "https://"+value+"/";
        }
        public static int TabIndex(string[] titles, string target) {
            target = Clean(target);
            int n=Number(target);
            if (n>=0) {
                if(n==0 || n>titles.Length) throw new ArgumentException("That tab number is out of range.");
                return n-1;
            }
            if (target=="last" && titles.Length>0) return titles.Length-1;
            Func<string,string> norm = s=>Regex.Replace(Clean(s),@"[^\p{L}\p{N}]","");
            string key=norm(target);
            if (key.Length==0) throw new ArgumentException("Say a tab number or title.");
            var hits=Enumerable.Range(0,titles.Length).Where(i=>norm(titles[i]).Contains(key)).ToArray();
            if (hits.Length!=1) throw new ArgumentException(hits.Length==0?"Tab not found.":"Several tabs match. Say the tab number.");
            return hits[0];
        }
        public static string[] FixedPhrases() {
            var list = Keys.Keys.Concat(Mouse).Concat(new[]{"cancel","go to sleep","stop listening","open chrome"}).ToList();
            foreach (var site in Sites.Keys) {
                list.Add("open "+site);
                list.Add("switch to "+site);
                list.Add("switch to tab "+site);
                list.Add("close "+site+" tab");
            }
            foreach (var site in new[]{"you tube","git hub","google maps","chat g p t","google drive","google meet","linked in","what's app"})
                list.Add("open "+site);
            foreach (var n in Numbers.Skip(1))
                foreach(var prefix in new[]{"switch to tab ","open tab ","close tab ","go to tab "})
                    list.Add(prefix+n);
            return list.ToArray();
        }
    }
}
