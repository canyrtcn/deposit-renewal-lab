using System;
using System.IO;
using System.Diagnostics;
using Microsoft.Win32;
using System.Windows.Forms;

static class Launcher {
    // Do not use shell associations, PATH, or a working-directory python.exe.
    static string Python() {
        foreach (var hive in new RegistryKey[]{ Registry.CurrentUser, Registry.LocalMachine }) {
            using (var key = hive.OpenSubKey(@"Software\Python\PythonCore\3.12\InstallPath")) {
                if (key == null) continue;
                string exe = key.GetValue("ExecutablePath") as string;
                if (File.Exists(exe)) return exe;
            }
        }
        string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string fallback = Path.Combine(local, @"Programs\Python\Python312\python.exe");
        if (File.Exists(fallback)) return fallback;
        throw new FileNotFoundException();
    }

    [STAThread]
    static int Main(string[] args) {
        bool test = args.Length == 1 && args[0] == "--self-test";
        bool native = args.Length == 1 && args[0] == "--native";
        if (args.Length > 0 && !test && !native) return 2;
        try {
            string root = AppDomain.CurrentDomain.BaseDirectory;
            string interpreter = test ? Environment.GetEnvironmentVariable("DRL_CI_PYTHON") : null;
            if (String.IsNullOrEmpty(interpreter)) interpreter = Python();
            var cmd = new ProcessStartInfo(interpreter,
                "-I -B -X utf8 \"" + Path.Combine(root, "start.py") + "\"" + (test ? " --self-test" : native ? " --native" : ""));
            cmd.UseShellExecute = false;
            cmd.CreateNoWindow = true;
            cmd.WorkingDirectory = root;
            using (var child = Process.Start(cmd)) {
                child.WaitForExit();
                return child.ExitCode;
            }
        } catch {
            if (!test && Environment.GetEnvironmentVariable("DRL_HEADLESS") != "1") MessageBox.Show("Python 3.12 and the application folder are required.", "Deposit Renewal Lab");
            return 1;
        }
    }
}
