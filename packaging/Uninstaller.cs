using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Reflection;
using System.Windows.Forms;
using Microsoft.Win32;

internal static class Uninstaller
{
    private const string RegistryPath = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\Yapper";

    [STAThread]
    private static void Main(string[] args)
    {
        try
        {
            if (args.Length == 0)
            {
                string temporary = Path.Combine(Path.GetTempPath(), "Yapper-Uninstall-" + Guid.NewGuid().ToString("N") + ".exe");
                File.Copy(Assembly.GetExecutingAssembly().Location, temporary);
                Process.Start(new ProcessStartInfo(temporary, "--wizard") { UseShellExecute = false });
                return;
            }
            if (args.Length != 1 || args[0] != "--wizard") return;
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new UninstallWindow());
        }
        catch (Exception error)
        {
            MessageBox.Show(error.Message, "Yapper Uninstall", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }

    private sealed class UninstallWindow : Form
    {
        private readonly Label status;
        private readonly Button action;
        private bool finished;

        internal UninstallWindow()
        {
            Text = "Uninstall Yapper";
            ClientSize = new Size(580, 410);
            StartPosition = FormStartPosition.CenterScreen;
            FormBorderStyle = FormBorderStyle.None;
            BackColor = Color.FromArgb(11, 11, 11);
            ForeColor = Color.FromArgb(246, 246, 246);
            Font = new Font("Segoe UI", 9f);
            DoubleBuffered = true;
            ShowInTaskbar = true;
            Icon = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location);

            var logo = new PictureBox { Left = 28, Top = 23, Width = 34, Height = 34, SizeMode = PictureBoxSizeMode.Zoom };
            if (Icon != null) logo.Image = Icon.ToBitmap();
            Controls.Add(logo);
            Controls.Add(Label("YAPPER", 78, 22, 300, 28, 13f, true, ForeColor));
            Controls.Add(Label("UNINSTALL", 78, 54, 300, 22, 8f, true, Color.FromArgb(160, 155, 255)));
            Button close = Button("×", 532, 22, 30, 30, Color.FromArgb(40, 40, 40), ForeColor);
            close.Click += (sender, e) => Close();
            Controls.Add(close);
            Controls.Add(Label("Thank you for using Yapper", 28, 94, 524, 42, 21f, false, ForeColor));
            Controls.Add(Label("We appreciate you being part of our journey.", 29, 145, 500, 28, 10f, false, Color.FromArgb(170, 170, 170)));

            var info = new Panel { Left = 28, Top = 187, Width = 524, Height = 91, BackColor = Color.FromArgb(28, 28, 28) };
            info.Controls.Add(Label("Your dictations and settings will remain on this computer.", 16, 10, 490, 25, 9f, false, ForeColor));
            info.Controls.Add(Label("Visit Amark Lab to learn more about what we're building.", 16, 37, 490, 24, 9f, false, Color.FromArgb(170, 170, 170)));
            var link = new LinkLabel { Left = 16, Top = 64, AutoSize = true, Text = "www.amarklab.in", LinkColor = Color.FromArgb(160, 155, 255), ActiveLinkColor = Color.White };
            link.LinkClicked += (sender, e) => Process.Start(new ProcessStartInfo("https://www.amarklab.in/") { UseShellExecute = true });
            info.Controls.Add(link);
            Controls.Add(info);

            status = Label("Quit Yapper before uninstalling.", 29, 291, 520, 42, 9f, false, Color.FromArgb(170, 170, 170));
            Controls.Add(status);
            action = Button("Uninstall Yapper", 390, 348, 162, 40, Color.FromArgb(255, 96, 69), Color.FromArgb(23, 23, 23));
            action.Font = new Font("Segoe UI", 9f, FontStyle.Bold);
            action.Click += UninstallClicked;
            Controls.Add(action);
            AcceptButton = action;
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

        private static Label Label(string text, int x, int y, int width, int height, float size, bool bold, Color color)
        {
            return new Label { Text = text, Left = x, Top = y, Width = width, Height = height, ForeColor = color,
                Font = new Font("Segoe UI", size, bold ? FontStyle.Bold : FontStyle.Regular), BackColor = Color.Transparent };
        }

        private static Button Button(string text, int x, int y, int width, int height, Color background, Color foreground)
        {
            var button = new Button { Text = text, Left = x, Top = y, Width = width, Height = height, BackColor = background,
                ForeColor = foreground, FlatStyle = FlatStyle.Flat, Cursor = Cursors.Hand, UseVisualStyleBackColor = false };
            button.FlatAppearance.BorderSize = 0;
            return button;
        }

        private void UninstallClicked(object sender, EventArgs e)
        {
            if (finished) { Close(); return; }
            try
            {
                string location;
                using (RegistryKey key = Registry.CurrentUser.OpenSubKey(RegistryPath))
                    location = key == null ? null : key.GetValue("InstallLocation") as string;
                string parent = Path.GetFullPath(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Yapper"));
                if (String.IsNullOrWhiteSpace(location)) throw new IOException("Yapper's installation location could not be found.");
                location = Path.GetFullPath(location).TrimEnd(Path.DirectorySeparatorChar);
                if (!String.Equals(Path.GetDirectoryName(location), parent, StringComparison.OrdinalIgnoreCase) ||
                    !Path.GetFileName(location).StartsWith("app-", StringComparison.OrdinalIgnoreCase))
                    throw new IOException("Yapper's installation location is invalid.");
                foreach (Process process in Process.GetProcessesByName("Yapper"))
                {
                    try
                    {
                        if (process.MainModule.FileName.StartsWith(location + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
                            throw new IOException("Quit Yapper from the system tray, then try again.");
                    }
                    finally { process.Dispose(); }
                }
                if (Directory.Exists(location)) Directory.Delete(location, true);
                string[] shortcuts = {
                    Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "Yapper.lnk"),
                    Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "Yapper.lnk")
                };
                foreach (string shortcut in shortcuts) if (File.Exists(shortcut)) File.Delete(shortcut);
                Registry.CurrentUser.DeleteSubKeyTree(RegistryPath, false);
                status.Text = "Yapper has been uninstalled. Thank you for using it.";
                action.Text = "Done";
                finished = true;
            }
            catch (Exception error) { status.Text = error.Message; }
        }
    }
}
