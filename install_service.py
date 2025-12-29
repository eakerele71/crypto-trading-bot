"""
Windows Service installer for Crypto Trading Bot.
Run as administrator: python install_service.py install
"""

import sys
import os
import win32serviceutil
import win32service
import win32event
import servicemanager
import socket
import subprocess
from pathlib import Path


class CryptoTradingBotService(win32serviceutil.ServiceFramework):
    _svc_name_ = "CryptoTradingBot"
    _svc_display_name_ = "Crypto Trading Bot Service"
    _svc_description_ = "Automated cryptocurrency trading bot with moving average strategy"

    def __init__(self, args):
        win32serviceutil.ServiceFramework.__init__(self, args)
        self.hWaitStop = win32event.CreateEvent(None, 0, 0, None)
        socket.setdefaulttimeout(60)
        self.is_alive = True

    def SvcStop(self):
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        win32event.SetEvent(self.hWaitStop)
        self.is_alive = False

    def SvcDoRun(self):
        servicemanager.LogMsg(servicemanager.EVENTLOG_INFORMATION_TYPE,
                              servicemanager.PYS_SERVICE_STARTED,
                              (self._svc_name_, ''))
        self.main()

    def main(self):
        # Get the directory where this script is located
        service_dir = Path(__file__).parent
        os.chdir(service_dir)
        
        # Start the trading bot
        try:
            cmd = [sys.executable, "main.py", "--config", "config_prod.yaml"]
            process = subprocess.Popen(cmd, cwd=service_dir)
            
            # Wait for stop signal
            while self.is_alive:
                if win32event.WaitForSingleObject(self.hWaitStop, 5000) == win32event.WAIT_OBJECT_0:
                    break
                    
                # Check if process is still running
                if process.poll() is not None:
                    servicemanager.LogErrorMsg(f"Trading bot process exited with code {process.returncode}")
                    break
            
            # Terminate the process
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=30)
                
        except Exception as e:
            servicemanager.LogErrorMsg(f"Service error: {e}")


if __name__ == '__main__':
    if len(sys.argv) == 1:
        servicemanager.Initialize()
        servicemanager.PrepareToHostSingle(CryptoTradingBotService)
        servicemanager.StartServiceCtrlDispatcher()
    else:
        win32serviceutil.HandleCommandLine(CryptoTradingBotService)