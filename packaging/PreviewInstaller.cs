using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;

internal static class PreviewInstaller
{
    [STAThread]
    private static int Main(string[] args)
    {
        try
        {
            // Used by the build to check the payload without changing the user's installation.
            if (args.Length == 2 && args[0] == "/extract")
            {
                string target = Path.GetFullPath(args[1]);
                if (Directory.Exists(target) && Directory.GetFileSystemEntries(target).Length != 0)
                    throw new IOException("The extraction destination must be empty.");
                ExtractPayload(target, null);
                return File.Exists(Path.Combine(target, "Yapper.exe")) ? 0 : 1;
            }
            if (args.Length != 0) throw new ArgumentException("Usage: Yapper-Setup.exe [/extract destination]");
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new SetupWindow());
            return 0;
        }
        catch (Exception error)
        {
            MessageBox.Show(error.Message, "Yapper Setup", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    private sealed class SetupWindow : Form
    {
        private readonly Label status;
        private readonly Label error;
        private readonly Button install;
        private readonly Button close;
        private readonly Panel progressFill;
        private readonly Panel progressTrack;
        private bool installing;

        internal SetupWindow()
        {
            Text = "Yapper Setup";
            Width = 580;
            Height = 410;
            StartPosition = FormStartPosition.CenterScreen;
            FormBorderStyle = FormBorderStyle.None;
            BackColor = Color.FromArgb(11, 11, 11);
            ForeColor = Color.FromArgb(246, 246, 246);
            Font = new Font("Segoe UI", 9f);
            DoubleBuffered = true;
            ShowInTaskbar = true;
            try { Icon = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location); } catch { }

            var brandIcon = new PictureBox { Left = 28, Top = 23, Width = 34, Height = 34, SizeMode = PictureBoxSizeMode.Zoom };
            if (Icon != null) brandIcon.Image = Icon.ToBitmap();
            Controls.Add(brandIcon);
            Controls.Add(MakeLabel("YAPPER", 78, 22, 300, 28, 13f, true, Color.FromArgb(246, 246, 246)));
            Controls.Add(MakeLabel("INSTALLER", 78, 54, 300, 22, 8f, true, Color.FromArgb(160, 155, 255)));

            close = MakeButton("×", 532, 22, 30, 30, Color.FromArgb(40, 40, 40), Color.White);
            close.Font = new Font("Segoe UI", 12f);
            close.FlatAppearance.BorderSize = 0;
            close.FlatAppearance.MouseOverBackColor = Color.FromArgb(65, 65, 65);
            close.TextAlign = ContentAlignment.MiddleCenter;
            close.AccessibleName = "Close installer";
            close.Text = "";
            close.Paint += (sender, eventArgs) => {
                var graphics = eventArgs.Graphics;
                graphics.SmoothingMode = SmoothingMode.AntiAlias;
                using (var pen = new Pen(close.Enabled ? Color.FromArgb(246, 246, 246) : Color.Gray, 1.5f))
                {
                    float x = close.ClientSize.Width / 2f;
                    float y = close.ClientSize.Height / 2f;
                    graphics.DrawLine(pen, x - 5, y - 5, x + 5, y + 5);
                    graphics.DrawLine(pen, x + 5, y - 5, x - 5, y + 5);
                }
            };
            close.Click += (sender, eventArgs) => Close();
            Controls.Add(close);

            Controls.Add(MakeLabel("Ready to set up Yapper", 28, 91, 520, 42, 23f, false, Color.FromArgb(246, 246, 246)));
            Controls.Add(MakeLabel("Install Yapper. Its speech engine is prepared after setup.", 29, 138, 500, 43, 10f, false, Color.FromArgb(170, 170, 170)));

            var info = new Panel { Left = 28, Top = 194, Width = 524, Height = 84, BackColor = Color.FromArgb(28, 28, 28) };
            info.Controls.Add(MakeLabel("1", 16, 17, 20, 26, 13f, false, Color.FromArgb(160, 155, 255)));
            info.Controls.Add(MakeLabel("Bundled Python 3.12", 42, 8, 450, 24, 10f, true, Color.FromArgb(246, 246, 246)));
            info.Controls.Add(MakeLabel("Dependencies install before setup. Your chosen model downloads afterwards.", 42, 35, 446, 40, 9f, false, Color.FromArgb(170, 170, 170)));
            Controls.Add(info);

            status = MakeLabel("Ready to install", 29, 291, 480, 20, 9f, false, Color.FromArgb(170, 170, 170));
            Controls.Add(status);
            progressTrack = new Panel { Left = 28, Top = 319, Width = 524, Height = 5, BackColor = Color.FromArgb(50, 50, 50) };
            progressFill = new Panel { Left = 0, Top = 0, Width = 0, Height = 5, BackColor = Color.FromArgb(255, 96, 69) };
            progressTrack.Controls.Add(progressFill);
            Controls.Add(progressTrack);

            error = MakeLabel("", 28, 326, 350, 56, 9f, false, Color.FromArgb(255, 144, 126));
            Controls.Add(error);
            install = MakeButton("Install Yapper  →", 390, 348, 162, 40, Color.FromArgb(255, 96, 69), Color.FromArgb(23, 23, 23));
            install.Font = new Font("Segoe UI", 9f, FontStyle.Bold);
            install.Click += InstallClicked;
            Controls.Add(install);
            AcceptButton = install;
            FormClosing += (sender, eventArgs) => { if (installing) eventArgs.Cancel = true; };
            Resize += (sender, eventArgs) => RoundCorners();
            RoundCorners();
        }

        private static Label MakeLabel(string text, int x, int y, int width, int height, float size, bool bold, Color color)
        {
            return new Label { Text = text, Left = x, Top = y, Width = width, Height = height,
                ForeColor = color, Font = new Font("Segoe UI", size, bold ? FontStyle.Bold : FontStyle.Regular),
                BackColor = Color.Transparent, UseMnemonic = false };
        }

        private static Button MakeButton(string text, int x, int y, int width, int height, Color background, Color foreground)
        {
            return new Button { Text = text, Left = x, Top = y, Width = width, Height = height,
                BackColor = background, ForeColor = foreground, FlatStyle = FlatStyle.Flat, Cursor = Cursors.Hand,
                TabStop = true, UseVisualStyleBackColor = false };
        }

        private void RoundCorners()
        {
            using (var shape = new GraphicsPath())
            {
                const int radius = 18;
                shape.AddArc(0, 0, radius, radius, 180, 90);
                shape.AddArc(Width - radius, 0, radius, radius, 270, 90);
                shape.AddArc(Width - radius, Height - radius, radius, radius, 0, 90);
                shape.AddArc(0, Height - radius, radius, radius, 90, 90);
                shape.CloseFigure();
                Region = new Region(shape);
            }
        }

        private void SetProgress(int percent, string message)
        {
            if (IsDisposed || !IsHandleCreated) return;
            BeginInvoke((Action)(() => {
                status.Text = message;
                progressFill.Width = Math.Max(0, Math.Min(progressTrack.Width, progressTrack.Width * percent / 100));
            }));
        }

        private async void InstallClicked(object sender, EventArgs eventArgs)
        {
            if (installing) return;
            installing = true;
            install.Enabled = false;
            install.Text = "Installing...";
            close.Enabled = false;
            error.Text = "";
            string basePath = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Yapper");
            string destination = Path.Combine(basePath, "app-" + DateTime.UtcNow.ToString("yyyyMMddHHmmss") + "-" + Guid.NewGuid().ToString("N").Substring(0, 8));
            try
            {
                status.Text = "Unpacking Yapper…";
                await Task.Run(() => ExtractPayload(destination, (percent, message) => SetProgress(percent * 45 / 100, percent == 100 ? "App files ready" : message)));
                string executable = Path.Combine(destination, "Yapper.exe");
                if (!File.Exists(executable)) throw new IOException("Installer payload is missing Yapper.exe.");
                status.Text = "Creating Python environment...";
                await Task.Run(() => PrepareDependencies(destination));
                status.Text = "Creating shortcuts…";
                CreateShortcut(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "Yapper.lnk"), executable, destination);
                CreateShortcut(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "Yapper.lnk"), executable, destination);
                using (RegistryKey key = Registry.CurrentUser.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\Yapper"))
                {
                    string uninstaller = Path.Combine(destination, "Uninstall Yapper.exe");
                    if (!File.Exists(uninstaller)) throw new IOException("Installer payload is missing the uninstaller.");
                    key.SetValue("DisplayName", "Yapper");
                    key.SetValue("DisplayVersion", "1.0.0");
                    key.SetValue("Publisher", "Amark Lab");
                    key.SetValue("URLInfoAbout", "https://www.amarklab.in/");
                    key.SetValue("DisplayIcon", executable);
                    key.SetValue("InstallLocation", destination);
                    key.SetValue("UninstallString", "\"" + uninstaller + "\"");
                    key.SetValue("NoModify", 1, RegistryValueKind.DWord);
                    key.SetValue("NoRepair", 1, RegistryValueKind.DWord);
                }
                status.Text = "Opening Yapper…";
                progressFill.Width = progressTrack.Width;
                var launch = new ProcessStartInfo(executable) { WorkingDirectory = destination, UseShellExecute = false };
                launch.EnvironmentVariables.Remove("ELECTRON_RUN_AS_NODE");
                Process.Start(launch);
                installing = false;
                Close();
            }
            catch (Exception exception)
            {
                status.Text = "Installation could not finish";
                error.Text = exception.Message;
                installing = false;
                close.Enabled = true;
                install.Enabled = true;
                install.Text = "Try again  →";
            }
        }

        private void PrepareDependencies(string destination)
        {
            string appPath = Path.Combine(destination, "resources", "app");
            var command = new ProcessStartInfo(Path.Combine(appPath, "python", "python.exe"), "run.py --install-only") {
                WorkingDirectory = appPath, UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardOutput = true, RedirectStandardError = true
            };
            using (var process = new Process { StartInfo = command })
            using (var log = new StreamWriter(Path.Combine(destination, "install.log")))
            {
                process.OutputDataReceived += (sender, args) => {
                    if (args.Data == null) return;
                    lock (log) { log.WriteLine(args.Data); log.Flush(); }
                    if (args.Data.Contains("installing dependencies")) SetProgress(60, "Installing dependencies (may take a few minutes)...");
                };
                process.ErrorDataReceived += (sender, args) => {
                    if (args.Data == null) return;
                    lock (log) { log.WriteLine(args.Data); log.Flush(); }
                };
                process.Start();
                process.BeginOutputReadLine();
                process.BeginErrorReadLine();
                process.WaitForExit();
                if (process.ExitCode != 0) throw new IOException("Dependency installation failed. See install.log in the installation folder.");
            }
            SetProgress(95, "Dependencies ready. Opening setup...");
        }
    }

    private static void ExtractPayload(string destination, Action<int, string> progress)
    {
        string source = Assembly.GetExecutingAssembly().Location;
        string temporaryZip = Path.Combine(Path.GetTempPath(), "yapper-preview-" + Guid.NewGuid().ToString("N") + ".zip");
        try
        {
            using (FileStream installer = File.OpenRead(source))
            {
                if (installer.Length < 8) throw new InvalidDataException("Installer payload is missing.");
                installer.Seek(-8, SeekOrigin.End);
                byte[] lengthBytes = new byte[8];
                if (installer.Read(lengthBytes, 0, 8) != 8) throw new EndOfStreamException();
                long zipLength = BitConverter.ToInt64(lengthBytes, 0);
                long zipOffset = installer.Length - 8 - zipLength;
                if (zipLength < 1 || zipOffset < 1) throw new InvalidDataException("Installer payload is invalid.");
                installer.Seek(zipOffset, SeekOrigin.Begin);
                using (FileStream output = File.Create(temporaryZip))
                {
                    byte[] buffer = new byte[1024 * 1024];
                    long left = zipLength;
                    while (left > 0)
                    {
                        int read = installer.Read(buffer, 0, (int)Math.Min(buffer.Length, left));
                        if (read == 0) throw new EndOfStreamException();
                        output.Write(buffer, 0, read);
                        left -= read;
                        if (progress != null) progress((int)(25 * (zipLength - left) / zipLength), "Preparing installation…");
                    }
                }
            }

            string root = Path.GetFullPath(destination).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
            Directory.CreateDirectory(destination);
            using (ZipArchive zip = ZipFile.OpenRead(temporaryZip))
            {
                long total = 0;
                foreach (ZipArchiveEntry entry in zip.Entries) total += entry.Length;
                if (total < 1) throw new InvalidDataException("Installer archive is empty.");
                long completed = 0;
                byte[] buffer = new byte[1024 * 1024];
                foreach (ZipArchiveEntry entry in zip.Entries)
                {
                    string name = entry.FullName.Replace('/', Path.DirectorySeparatorChar);
                    string target = Path.GetFullPath(Path.Combine(destination, name));
                    if (!target.StartsWith(root, StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException("Installer archive contains an invalid path.");
                    if (name.EndsWith(Path.DirectorySeparatorChar.ToString()))
                    {
                        Directory.CreateDirectory(target);
                        continue;
                    }
                    Directory.CreateDirectory(Path.GetDirectoryName(target));
                    using (Stream input = entry.Open())
                    using (FileStream output = File.Create(target))
                    {
                        int count;
                        while ((count = input.Read(buffer, 0, buffer.Length)) > 0)
                        {
                            output.Write(buffer, 0, count);
                            completed += count;
                            if (progress != null) progress(25 + (int)(74 * completed / total), "Installing app files…");
                        }
                    }
                }
            }
            if (progress != null) progress(100, "Installation complete");
        }
        finally
        {
            if (File.Exists(temporaryZip)) File.Delete(temporaryZip);
        }
    }

    private static void CreateShortcut(string path, string executable, string workingDirectory)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        Type shellType = Type.GetTypeFromProgID("WScript.Shell");
        dynamic shell = Activator.CreateInstance(shellType);
        dynamic shortcut = shell.CreateShortcut(path);
        shortcut.TargetPath = executable;
        shortcut.WorkingDirectory = workingDirectory;
        shortcut.IconLocation = executable + ",0";
        shortcut.Save();
    }
}
