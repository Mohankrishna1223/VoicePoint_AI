using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Forms;
using System.Text.RegularExpressions;

namespace Meo {
    internal class Chrome {
        [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
        [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
        [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
        [DllImport("user32.dll")] static extern bool ShowWindowAsync(IntPtr h,int cmd);
        [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out int pid);
        [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(System.Drawing.Point pt);
        [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr hwnd,uint flags);
        [DllImport("user32.dll")] static extern void mouse_event(uint flags,int x,int y,int data,UIntPtr extra);
        [DllImport("user32.dll")] static extern uint SendInput(uint count,Input[] events,int size);
        [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb,IntPtr param);
        delegate bool EnumProc(IntPtr h,IntPtr param);

        // x64 INPUT with KEYBDINPUT at offset 8. Unicode input never interprets dictated shortcuts.
        [StructLayout(LayoutKind.Explicit,Size=40)]
        struct Input {
            [FieldOffset(0)] public uint type;
            [FieldOffset(10)] public ushort scan;
            [FieldOffset(12)] public uint flags;
        }
        internal static readonly string Exe = new[]{
            Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
            Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData)
        }.Select(folder=>Path.Combine(folder,@"Google\Chrome\Application\chrome.exe")).FirstOrDefault(File.Exists);
        readonly IntPtr testWindow;
        IntPtr window;
        public Chrome(IntPtr only=default(IntPtr)) { testWindow=only; }
        static bool IsChrome(IntPtr h) {
            int pid;
            if (h==IntPtr.Zero || !IsWindowVisible(h) || GetWindowThreadProcessId(h,out pid)==0) return false;
            try { using(var proc=Process.GetProcessById(pid)) return proc.ProcessName=="chrome"; }
            catch(ArgumentException) { return false; }
        }
        List<IntPtr> Windows() {
            var result=new List<IntPtr>();
            EnumWindows((h,p)=>{
                if((testWindow==IntPtr.Zero || testWindow==h) && IsChrome(h)) result.Add(h);
                return true;
            },IntPtr.Zero);
            return result;
        }
        void Focus(IntPtr h) {
            window=h;
            if(IsIconic(h)) ShowWindowAsync(h,9);
            if(GetForegroundWindow()!=h) SetForegroundWindow(h);
            for(int i=0;i<15 && GetForegroundWindow()!=h;i++) Thread.Sleep(40);
            Guard();
        }
        void Guard() {
            if (GetForegroundWindow()!=window || !IsChrome(window))
                throw new InvalidOperationException("Focus Chrome and try again.");
        }
        void Keys(string keys) {
            Guard();
            SendKeys.SendWait(keys);
            Thread.Sleep(90);
        }
        void Text(string text) {
            if(text.Length>1000 || text.Any(Char.IsControl)) throw new ArgumentException("Please dictate a shorter phrase.");
            foreach(char ch in text) {
                Guard();
                var inputs=new[]{new Input{type=1,scan=ch,flags=4},new Input{type=1,scan=ch,flags=6}};
                if(SendInput(2,inputs,40)!=2) throw new InvalidOperationException("Could not enter text.");
            }
        }
        static IEnumerable<AutomationElement> Tabs(IntPtr h) {
            // Walk Chrome's tab strip only. A webpage can have its own unrelated ARIA tabs.
            var root=AutomationElement.FromHandle(h);
            var walker=TreeWalker.ControlViewWalker;
            var queue=new Queue<AutomationElement>();
            queue.Enqueue(root);
            while(queue.Count>0) {
                var el=queue.Dequeue();
                var type=el.Current.ControlType;
                if(type==ControlType.TabItem) { yield return el; continue; }
                if(type==ControlType.Document || type==ControlType.ToolBar || type==ControlType.Menu) continue;
                for(var child=walker.GetFirstChild(el);child!=null;child=walker.GetNextSibling(child))
                    queue.Enqueue(child);
            }
        }
        void Tab(string target,bool close) {
            var tabs=new List<Tuple<IntPtr,AutomationElement>>();
            var active=window;
            foreach(var h in Windows()) {
                if((Commands.Number(target)>=0 || target=="last") && h!=active) continue;
                foreach(var tab in Tabs(h)) tabs.Add(Tuple.Create(h,tab));
            }
            int idx=Commands.TabIndex(tabs.Select(t=>t.Item2.Current.Name).ToArray(),target);
            var match=tabs[idx];
            Focus(match.Item1);
            var selection=(SelectionItemPattern)match.Item2.GetCurrentPattern(SelectionItemPattern.Pattern);
            selection.Select();
            Thread.Sleep(150);
            if(!selection.Current.IsSelected) throw new InvalidOperationException("Couldn't select the tab.");
            if(close) Keys("^w");
        }
        void CheckPointer() {
            Guard();
            if(GetAncestor(WindowFromPoint(Cursor.Position),2)!=window)
                throw new InvalidOperationException("Move the mouse over Chrome first.");
        }
        void Mouse(uint flags,int delta=0) { mouse_event(flags,0,0,delta,UIntPtr.Zero); }
        void Click(string command) {
            CheckPointer();
            for(int n=0;n<(command=="double click"?2:1);n++){
                CheckPointer();
                Mouse(command=="right click"?8u:2u);
                Mouse(command=="right click"?16u:4u);
                Thread.Sleep(55);
            }
        }
        void ClickLabel(string label) {
            var doc=AutomationElement.FromHandle(window).FindFirst(TreeScope.Descendants,
                new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Document));
            if(doc==null) throw new ArgumentException("Open a webpage first.");
            var nodes=doc.FindAll(TreeScope.Descendants,new AndCondition(
                new PropertyCondition(AutomationElement.NameProperty,label,PropertyConditionFlags.IgnoreCase),
                new PropertyCondition(AutomationElement.IsOffscreenProperty,false)));
            var matches=nodes.Cast<AutomationElement>().Where(n=>new[]{ControlType.Button,ControlType.Hyperlink,
                ControlType.Edit,ControlType.CheckBox,ControlType.RadioButton,ControlType.MenuItem}.Contains(n.Current.ControlType)).ToArray();
            if(matches.Length!=1) throw new ArgumentException("Say a unique visible link, field or button name.");
            var pt=matches[0].GetClickablePoint();
            Guard();
            Cursor.Position=new System.Drawing.Point((int)pt.X,(int)pt.Y);
            Click("click");
        }
        void Move(string command) {
            var rect=AutomationElement.FromHandle(window).Current.BoundingRectangle;
            var pos=Cursor.Position;
            if(command=="center mouse" || command=="move to center") {
                Guard();
                Cursor.Position=new System.Drawing.Point((int)(rect.Left+rect.Width/2),(int)(rect.Top+rect.Height/2));
                return;
            }
            var m=Regex.Match(command,@"^(move|drag|scroll)(?: mouse)? (up|down|left|right)(?: (\d{1,4}|\w+)(?: pixels?)?)?$");
            if(!m.Success) throw new ArgumentException("Say move left, right, up or down.");
            string dir=m.Groups[2].Value;
            bool scroll=m.Groups[1].Value=="scroll";
            int count=m.Groups[3].Success?Commands.Number(m.Groups[3].Value):(scroll?4:100);
            if(count<1 || count>(scroll?20:2000)) throw new ArgumentException("Try a smaller distance.");
            if(scroll) {
                if(dir!="up" && dir!="down") throw new ArgumentException("Say scroll up or down.");
                if(GetAncestor(WindowFromPoint(pos),2)!=window) Move("center mouse");
                CheckPointer();
                Mouse(0x800,(dir=="up"?120:-120)*count);
                return;
            }
            bool drag=m.Groups[1].Value=="drag";
            if(drag){CheckPointer();Mouse(2);}
            try {
                for(int i=1;i<=12;i++) {
                    Guard();
                    int dx=dir=="left"?-1:dir=="right"?1:0;
                    int dy=dir=="up"?-1:dir=="down"?1:0;
                    int x=(int)Math.Min(rect.Right-10,Math.Max(rect.Left+10,pos.X+dx*count*i/12));
                    int y=(int)Math.Min(rect.Bottom-10,Math.Max(rect.Top+10,pos.Y+dy*count*i/12));
                    var next=new System.Drawing.Point(x,y);
                    if(GetAncestor(WindowFromPoint(next),2)!=window) throw new InvalidOperationException("Pointer outside Chrome.");
                    Cursor.Position=next;
                    Thread.Sleep(8);
                }
            } finally { if(drag) Mouse(4); }
        }
        void Navigate(string url) {
            if(testWindow!=IntPtr.Zero) { Keys("^t"); Keys("^l"); Text(url); Keys("{ENTER}"); return; }
            if(Exe==null) throw new InvalidOperationException("Install Google Chrome first.");
            Process.Start(new ProcessStartInfo(Exe,"\""+url+"\""){UseShellExecute=false});
        }
        public void Execute(string raw) {
            string cmd=Commands.Clean(raw);
            if(cmd=="cancel" || cmd=="go to sleep") return;
            if(cmd=="open chrome" || cmd=="open google chrome") { Navigate("chrome://newtab/");return; }
            var m=Regex.Match(cmd,@"^(?:open|visit|go to) (.+)$");
            if(m.Success && !Commands.Keys.ContainsKey(cmd) && !Regex.IsMatch(cmd,@"^(open|go to) (?:tab\b|.+ tab$)")) {
                Navigate(Commands.Domain(m.Groups[1].Value));return;
            }
            if(Regex.IsMatch(cmd,@"^search (?:for )?.+")) {
                Navigate("https://www.google.com/search?q="+Uri.EscapeDataString(Regex.Replace(cmd,@"^search (?:for )?","")));return;
            }
            var windows=Windows();
            if(windows.Count==0) {
                if(cmd.Contains("new tab")) {Navigate("chrome://newtab/");return;}
                throw new InvalidOperationException("Open Chrome first.");
            }
            window=windows[0];
            string keys;
            if(Commands.Keys.TryGetValue(cmd,out keys)) {Focus(window);Keys(keys);return;}
            m=Regex.Match(cmd,@"^(switch to|open|close|go to) (?:the )?(?:tab )?(.+?)(?: tab)?$");
            if(m.Success) { Tab(m.Groups[2].Value,m.Groups[1].Value=="close");return; }
            Focus(window);
            if(cmd.StartsWith("type ")) Text(raw.Trim().Substring(5).Trim());
            else if(cmd.StartsWith("find ")) {Keys("^f");Text(cmd.Substring(5));}
            else if(cmd.StartsWith("click ")) ClickLabel(Regex.Replace(cmd,@"^click (on )?",""));
            else if(Commands.Mouse.Contains(cmd) && cmd.EndsWith("click")) Click(cmd);
            else Move(cmd);
        }
    }
}
