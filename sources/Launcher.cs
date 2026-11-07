using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

public class Settings {
    public string applicationDirectory { get; set; }
    public string pythonPath { get; set; }
    public string birdboxDirectory { get; set; }
    public string birdnetExecutable { get; set; }
    public int port { get; set; }
}

// A Windows job owns only this launcher's server and its descendants.
// Closing its handle stops that tree; existing Python/browser processes are untouched.
public sealed class OwnedJob : IDisposable {
    [StructLayout(LayoutKind.Sequential)] struct Basic {
        public long a, b; public uint flags; public UIntPtr min, max;
        public uint limit; public UIntPtr affinity; public uint priority, scheduling;
    }
    [StructLayout(LayoutKind.Sequential)] struct IO {
        public ulong a,b,c,d,e,f;
    }
    [StructLayout(LayoutKind.Sequential)] struct Extended {
        public Basic basic; public IO io; public UIntPtr a,b,c,d;
    }
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode)] static extern IntPtr CreateJobObject(IntPtr p, string name);
    [DllImport("kernel32.dll")] static extern bool SetInformationJobObject(IntPtr job, int type, IntPtr data, uint size);
    [DllImport("kernel32.dll")] static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
    IntPtr handle;
    public OwnedJob() {
        handle = CreateJobObject(IntPtr.Zero, null);
        Extended value = new Extended(); value.basic.flags = 0x2000;
        int size = Marshal.SizeOf(value); IntPtr ptr = Marshal.AllocHGlobal(size);
        try {
            Marshal.StructureToPtr(value, ptr, false);
            if(handle == IntPtr.Zero || !SetInformationJobObject(handle, 9, ptr, (uint)size))
                throw new Exception("无法建立应用进程管理。");
        } finally { Marshal.FreeHGlobal(ptr); }
    }
    public void Assign(Process p) {
        if(!AssignProcessToJobObject(handle, p.Handle)) throw new Exception("无法管理应用服务进程。");
    }
    public void Dispose() { if(handle != IntPtr.Zero) { CloseHandle(handle); handle = IntPtr.Zero; } }
}

public class Desktop : Form {
    readonly Settings config;
    Process server;
    OwnedJob job;
    readonly Label status = new Label();
    readonly Button open = new Button();
    readonly ProgressBar progress = new ProgressBar();
    readonly string logPath;
    readonly object logLock = new object();
    bool closing;
    bool ready;
    public Desktop(Settings settings) {
        config=settings;
        logPath=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"runtime.log");
        Text="声境哨兵"; Size=new Size(430,240);
        StartPosition=FormStartPosition.CenterScreen;
        FormBorderStyle=FormBorderStyle.FixedDialog; MaximizeBox=false;
        Font=new Font("Microsoft YaHei UI",10); BackColor=Color.FromArgb(18,22,31); ForeColor=Color.White;
        Label title=new Label {Text="声境哨兵", Location=new Point(26,22), AutoSize=true, Font=new Font(Font.FontFamily,19,FontStyle.Bold)};
        status.Text="正在启动…"; status.Location=new Point(28,73); status.Size=new Size(365,30);
        progress.Location=new Point(28,112); progress.Size=new Size(365,6); progress.Style=ProgressBarStyle.Marquee;
        open.Text="打开工作台"; open.Location=new Point(28,143); open.Size=new Size(170,36); open.Enabled=false;
        open.Click+=(s,e)=>OpenBrowser();
        Button exit=new Button {Text="关闭程序",Location=new Point(220,143),Size=new Size(170,36)};
        exit.Click+=(s,e)=>Close();
        Controls.AddRange(new Control[]{title,status,progress,open,exit});
        Shown+=async (s,e)=>{
            try { await Task.Run(()=>StartServer()); if(!closing) {ready=true; status.Text="已就绪 · 本机版"; progress.Visible=false; open.Enabled=true; OpenBrowser();} }
            catch(Exception ex) {if(!closing) {status.Text="启动失败"; progress.Visible=false; MessageBox.Show(this,ex.Message,"声境哨兵");}}
        };
        FormClosing+=(s,e)=>{
            // A run is active if its manifest is still marked running.
            if(ready && HasActiveRun() && MessageBox.Show(this,"有分析正在运行。关闭将中止分析，是否关闭？","声境哨兵",MessageBoxButtons.YesNo)!=DialogResult.Yes) {e.Cancel=true;return;}
            closing=true; StopServer();
        };
    }
    bool HasActiveRun() {
        string root=Path.Combine(config.applicationDirectory,"runs");
        if(!Directory.Exists(root)) return false;
        foreach(string path in Directory.GetFiles(root,"manifest.json",SearchOption.AllDirectories)) {
            try {
                if(server!=null && File.GetLastWriteTimeUtc(path)>=server.StartTime.ToUniversalTime()
                    && File.ReadAllText(path).Contains("\"status\": \"running\"")) return true;
            } catch { }
        }
        return false;
    }
    public static void Validate(Settings c) {
        if(c==null || c.port<1024 || c.port>65535) throw new Exception("启动配置无效。");
        foreach(char ch in c.birdnetExecutable) {
            if(ch > 127) throw new Exception("BirdNET 运行库暂不兼容中文安装路径。\n请将整个程序文件夹解压到英文路径，例如 D:\\EcoSoundSentinel，再双击运行。");
        }
        foreach(string path in new string[]{c.pythonPath,c.birdnetExecutable,
            Path.Combine(c.applicationDirectory,"run_ui.py"),Path.Combine(c.applicationDirectory,"app.py"),
            Path.Combine(c.applicationDirectory,".web-deps","starlette","__init__.py"),
            Path.Combine(c.birdboxDirectory,"models","Just-Bird.pt")})
            if(!File.Exists(path)) throw new Exception("缺少运行文件：\n"+path+"\n请保留原项目与 BirdBox/BirdNET 安装目录。");
    }
    string Url { get {return "http://127.0.0.1:"+config.port+"/";} }
    void Log(string line) {if(line==null)return; lock(logLock) File.AppendAllText(logPath,line+Environment.NewLine,Encoding.UTF8);}
    public void StartServer() {
        Validate(config);
        TcpListener listener=new TcpListener(IPAddress.Loopback,config.port);
        try {listener.Start();} catch(SocketException) {throw new Exception("端口 "+config.port+" 已被占用，请先关闭先前启动的本机版。");} finally {listener.Stop();}
        var info=new ProcessStartInfo(config.pythonPath, "-u \""+Path.Combine(config.applicationDirectory,"run_ui.py")+"\"");
        info.WorkingDirectory=config.applicationDirectory; info.UseShellExecute=false; info.CreateNoWindow=true;
        info.RedirectStandardOutput=true; info.RedirectStandardError=true;
        info.StandardOutputEncoding=Encoding.UTF8; info.StandardErrorEncoding=Encoding.UTF8;
        info.EnvironmentVariables["PYTHONIOENCODING"]="utf-8";
        info.EnvironmentVariables["PYTHONNOUSERSITE"]="1";
        info.EnvironmentVariables.Remove("PYTHONPATH");
        info.EnvironmentVariables.Remove("PYTHONHOME");
        info.EnvironmentVariables["ECOSOUND_UI_PORT"]=config.port.ToString();
        info.EnvironmentVariables["ECOSOUND_BIRDBOX"]=config.birdboxDirectory;
        info.EnvironmentVariables["ECOSOUND_BIRDNET"]=config.birdnetExecutable;
        info.EnvironmentVariables["ECOSOUND_ENGINE_PYTHON"]=config.pythonPath;
        job=new OwnedJob(); server=new Process {StartInfo=info};
        server.OutputDataReceived+=(s,e)=>Log(e.Data); server.ErrorDataReceived+=(s,e)=>Log(e.Data);
        if(closing) return;
        server.Start();
        try {job.Assign(server);} catch {server.Kill();throw;}
        server.BeginOutputReadLine();server.BeginErrorReadLine();
        for(int i=0;i<120;i++) {
            if(closing) throw new Exception("已取消启动。");
            if(server.HasExited) throw new Exception("应用服务已退出，请查看 runtime.log。");
            try {
                HttpWebRequest req=(HttpWebRequest)WebRequest.Create(Url+"_stcore/health");req.Timeout=1000;req.Proxy=null;
                using(var response=(HttpWebResponse)req.GetResponse()) {
                    if(response.StatusCode==HttpStatusCode.OK) return;
                }
            } catch(WebException) { }
            Thread.Sleep(500);
        }
        throw new Exception("启动超时，请查看 runtime.log。");
    }
    public void StopServer() {
        if(job!=null) {job.Dispose();job=null;}
        if(server!=null) {try {if(!server.HasExited)server.WaitForExit(5000);} catch{} server.Dispose();server=null;}
    }
    void OpenBrowser() {
        string edge=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),"Microsoft","Edge","Application","msedge.exe");
        try {
            if(File.Exists(edge)) Process.Start(new ProcessStartInfo(edge,"--app="+Url){UseShellExecute=true});
            else Process.Start(new ProcessStartInfo(Url){UseShellExecute=true});
        } catch(Exception ex) {MessageBox.Show(this,"请在浏览器打开："+Url+"\n"+ex.Message);}
    }
    [STAThread] public static int Main(string[] args) {
        string root=AppDomain.CurrentDomain.BaseDirectory;
        try {
            var c=new JavaScriptSerializer().Deserialize<Settings>(File.ReadAllText(Path.Combine(root,"settings.json"),Encoding.UTF8));
            c.applicationDirectory=Path.GetFullPath(Path.Combine(root,c.applicationDirectory));
            c.pythonPath=Path.GetFullPath(Path.Combine(root,c.pythonPath));
            c.birdboxDirectory=Path.GetFullPath(Path.Combine(root,c.birdboxDirectory));
            c.birdnetExecutable=Path.GetFullPath(Path.Combine(root,c.birdnetExecutable));
            Validate(c);
            if(args.Length>0 && args[0]=="--check") {File.WriteAllText(Path.Combine(root,"check-result.txt"),"PASS: runtime paths available",Encoding.UTF8);return 0;}
            if(args.Length>0 && args[0]=="--smoke-test") {
                using(var app=new Desktop(c)) {
                    try {app.StartServer();File.WriteAllText(Path.Combine(root,"smoke-result.txt"),"PASS: native EXE started owned local server; health HTTP 200; no audio playback",Encoding.UTF8);}
                    finally {app.StopServer();}
                }
                return 0;
            }
            bool created;
            using(var mutex=new Mutex(true,"Local\\EcoSoundSentinelDesktop"+c.port,out created)) {
                if(!created) {Process.Start(new ProcessStartInfo("http://127.0.0.1:"+c.port+"/"){UseShellExecute=true});return 0;}
                Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
                Application.Run(new Desktop(c));
            }
            return 0;
        } catch(Exception ex) {
            File.WriteAllText(Path.Combine(root,"startup-error.txt"),ex.ToString(),Encoding.UTF8);
            if(args.Length==0) MessageBox.Show(ex.Message,"声境哨兵 · 启动失败");
            return 1;
        }
    }
}
