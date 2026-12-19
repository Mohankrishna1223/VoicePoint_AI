using System;
using System.IO;
using System.Threading;
using System.Diagnostics;
using System.Speech.Synthesis;
using System.Speech.Recognition;
using System.Linq;
using System.Windows.Automation;

namespace Meo {
    class Tests {
        static void Check(bool ok,string reason) {
            if(!ok) throw new Exception(reason);
            Console.WriteLine("Passed: "+reason);
        }
        static void Speech() {
            Check(Listener.Decode("open youtube",false,1)==null,"ignore without wake");
            Check(Listener.Decode("Hey Meo",false,1)=="","arm");
            Check(Listener.Decode("hey me oh, new tab",false,1)=="new tab","single phrase");
            Check(Listener.Decode("close tab",true,.4f)==null,"reject uncertain close");
            Check(Commands.Domain("example dot co dot in")=="https://example.co.in/","spoken domain");
            Check(Commands.TabIndex(new[]{"Mail","GitHub"},"git hub")==1,"title");
            Check(Commands.TabIndex(new[]{"Mail","GitHub"},"two")==1,"number");
            try {Commands.TabIndex(new[]{"Mail A","Mail B"},"Mail");throw new Exception("ambiguous");}
            catch(ArgumentException){}
            using(var recognizer=new Listener()) {
                foreach(var words in new[]{"new tab","close tab","hey me oh","hey me oh new tab","hey me oh scroll down","hey me oh open you tube","hey me oh switch to tab three","hey me oh open example dot com","hey me oh type hello world","hey me oh switch to github","hey me oh close tab two"}) {
                    using(var audio=new MemoryStream())
                    using(var voice=new SpeechSynthesizer()) {
                        voice.SetOutputToWaveStream(audio);
                        voice.Speak(words);
                        voice.SetOutputToNull();
                        audio.Position=0;
                        recognizer.Engine.SetInputToWaveStream(audio);
                        var result=recognizer.Engine.Recognize();
                        Console.WriteLine(words+" => "+(result==null?"no match":result.Text+" "+result.Confidence));
                        if(!words.StartsWith("hey")) Check(result==null || Listener.Decode(result.Text,false,result.Confidence)==null,"ignore ambient command");
                        if(words.EndsWith("dot com")) Check(result!=null && Listener.Decode(result.Text,false,result.Confidence)=="open example dot com","domain audio");
                        if(words=="hey me oh new tab") Check(result!=null && Listener.Decode(result.Text,false,result.Confidence)=="new tab","synthetic wake and command");
                    }
                }
                recognizer.Arm(true);
                Check(recognizer.Engine.EmulateRecognize("close tab")!=null,"follow up grammar");
            }
        }
        static void Browser() {
            var folder=Path.Combine(Path.GetTempPath(),"meo-test-"+Guid.NewGuid());
            Directory.CreateDirectory(folder);
            File.WriteAllText(Path.Combine(folder,"test.html"),"<title>MeoFixture</title><input aria-label='Message' oninput='document.title=this.value'><button onclick='document.title=\"Clicked\"'>Apply</button>");
            using(var p=Process.Start(Chrome.Exe,"--no-first-run --no-default-browser-check --force-renderer-accessibility --user-data-dir=\""+folder+"\" \""+Path.Combine(folder,"test.html")+"\"")) {
                try {
                    for(int i=0;i<100;i++) {
                        p.Refresh();
                        if(p.MainWindowTitle.Contains("MeoFixture")) break;
                        Thread.Sleep(150);
                    }
                    Check(p.MainWindowTitle.Contains("MeoFixture"),"temporary Chrome");
                    var c=new Chrome(p.MainWindowHandle);
                    Thread.Sleep(800);
                    c.Execute("new tab");
                    Thread.Sleep(500);
                    p.Refresh();
                    Check(!p.MainWindowTitle.Contains("MeoFixture"),"new tab");
                    c.Execute("switch to MeoFixture");
                    p.Refresh();
                    Check(p.MainWindowTitle.Contains("MeoFixture"),"activate by name");
                    c.Execute("close tab two");
                    Thread.Sleep(400);
                    p.Refresh();
                    Check(p.MainWindowTitle.Contains("MeoFixture"),"close by number");
                    c.Execute("click Message");
                    c.Execute("type Testing");
                    Thread.Sleep(250);
                    p.Refresh();
                    Check(p.MainWindowTitle.Contains("Testing"),"type");
                    c.Execute("click Apply");
                    Thread.Sleep(250);
                    p.Refresh();
                    Check(p.MainWindowTitle.Contains("Clicked"),"click by label");
                } finally { if(!p.HasExited) p.CloseMainWindow(); }
            }
        }
        [STAThread] public static int Main(string[] args) {
            try {if(args.Contains("chrome")) Browser();else Speech();return 0;}
            catch(Exception ex){Console.WriteLine(ex);return 1;}
        }
    }
}
