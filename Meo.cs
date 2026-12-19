using System;
using System.Drawing;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;
using System.Speech.Recognition;
using System.Media;
using System.Runtime.InteropServices;

namespace Meo {
    internal class Listener : IDisposable {
        public readonly SpeechRecognitionEngine Engine;
        readonly Grammar wake, follow;
        public Listener() {
            var info=SpeechRecognitionEngine.InstalledRecognizers().FirstOrDefault(r=>r.Culture.Name=="en-US");
            if(info==null) throw new InvalidOperationException("Install English (United States) speech recognition in Windows.");
            Engine=new SpeechRecognitionEngine(info);
            Engine.EndSilenceTimeout=TimeSpan.FromMilliseconds(450);
            Engine.EndSilenceTimeoutAmbiguous=TimeSpan.FromMilliseconds(850);
            Func<GrammarBuilder> command=()=>{
                var fixedWords=new GrammarBuilder(new Choices(Commands.FixedPhrases())){Culture=info.Culture};
                var variable=new GrammarBuilder(new Choices(Commands.Prefixes)){Culture=info.Culture};
                variable.AppendDictation();
                var domain=new GrammarBuilder(new Choices("open","visit","go to")){Culture=info.Culture};
                domain.AppendDictation();
                domain.Append(new Choices("dot com","dot net","dot org","dot in","dot co dot in","dot co dot uk",
                    "dot dev","dot io","dot ai","dot edu","dot gov","dot app","dot tech","dot co","dot me"));
                return new GrammarBuilder(new Choices(fixedWords,domain,variable)){Culture=info.Culture};
            };
            var start=new GrammarBuilder(new Choices("hey me o","hey me oh","hey meo","hey mio")){Culture=info.Culture};
            start.Append(command(),0,1);
            wake=new Grammar(start){Name="Wake"};
            follow=new Grammar(command()){Name="Command",Enabled=false};
            Engine.LoadGrammar(wake);
            Engine.LoadGrammar(follow);
        }
        public void Arm(bool on) { follow.Enabled=on; }
        public static string Decode(string phrase,bool armed,float confidence) {
            var match=Regex.Match(phrase.Trim(),@"^hey\s+(?:me\s*oh?|mio)\b[,\s.!?]*",RegexOptions.IgnoreCase);
            if(!armed && !match.Success) return null;
            string cmd=match.Success?phrase.Trim().Substring(match.Length).Trim():phrase.Trim();
            if(confidence < (cmd.StartsWith("close",StringComparison.OrdinalIgnoreCase) ? .72f : .56f)) return null;
            return cmd;
        }
        public void Dispose() { Engine.Dispose(); }
    }

    internal class Agent : ApplicationContext {
        [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
        readonly NotifyIcon tray=new NotifyIcon();
        readonly Control dispatcher=new Control();
        readonly Chrome chrome=new Chrome();
        volatile bool stopped;
        readonly EventWaitHandle ready;
        Agent(EventWaitHandle start) {
            ready=start;
            dispatcher.CreateControl();
            var handle=dispatcher.Handle;
            var menu=new ContextMenuStrip();
            menu.Items.Add("Exit Meo",null,(s,e)=>ExitThread());
            tray.Icon=SystemIcons.Information;
            tray.ContextMenuStrip=menu;
            tray.Text="Meo • Starting";
            tray.Visible=true;
            new Thread(Listen){IsBackground=true,Name="Meo recognition"}.Start();
        }
        void Notify(string message) {
            if(!stopped) tray.ShowBalloonTip(2500,"Hey Meo",message,ToolTipIcon.Info);
        }
        void Listen() {
            try {
                using(var listener=new Listener()) {
                    listener.Engine.SetInputToDefaultAudioDevice();
                    dispatcher.Invoke(new Action(()=>{
                        tray.Text="Meo • Say Hey Meo";
                        Notify("Listening locally. Say “Hey Meo, new tab”. Right-click here to exit.");
                        ready.Set();
                    }));
                    bool armed=false;
                    while(!stopped) {
                        var result=listener.Engine.Recognize(TimeSpan.FromSeconds(armed?8:20));
                        if(stopped) return;
                        string command=result==null?null:Listener.Decode(result.Text,armed,result.Confidence);
                        bool wasArmed=armed;
                        armed=command=="";
                        listener.Arm(armed);
                        dispatcher.Invoke(new Action(()=>{
                            tray.Text=armed?"Meo • Listening for a command":"Meo • Say Hey Meo";
                            if(armed) {SystemSounds.Asterisk.Play();return;}
                            if(command==null) {
                                if(wasArmed) Notify("No clear command. Say Hey Meo again.");
                                return;
                            }
                            if(Commands.Clean(command)=="stop listening"){ExitThread();return;}
                            try {chrome.Execute(command);}
                            catch(Exception error){Notify(error.Message);}
                        }));
                    }
                }
            } catch(Exception ex) {
                if(!stopped) dispatcher.BeginInvoke(new Action(()=>{
                    MessageBox.Show("Could not listen. Check your microphone and Windows speech settings.\n"+ex.Message,"Meo");
                    ExitThread();
                }));
            }
        }
        protected override void ExitThreadCore() {
            stopped=true;
            tray.Visible=false;
            tray.Dispose();
            base.ExitThreadCore();
        }
        [STAThread]
        public static int Main(string[] args) {
            SetProcessDPIAware();
            Application.EnableVisualStyles();
            using(var mutex=new Mutex(false,@"Local\VoicePointMeoAgent"))
            using(var ready=new EventWaitHandle(false,EventResetMode.ManualReset,@"Local\VoicePointMeoReady")) {
                try {if(!mutex.WaitOne(0))return 0;} catch(AbandonedMutexException) {}
                try { Application.Run(new Agent(ready)); }
                finally { mutex.ReleaseMutex(); }
                return 0;
            }
        }
    }
}
