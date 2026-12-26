#define UNICODE
#define _UNICODE
#include <windows.h>
#include <wchar.h>
#include <stdio.h>

static wchar_t root[32768], python[32768], command[32768];
int WINAPI wWinMain(HINSTANCE instance, HINSTANCE prev, PWSTR args, int show) {
    DWORD length = GetModuleFileNameW(NULL, root, 32768);
    if (!length || length >= 16000) return 2;
    wchar_t *tail = wcsrchr(root, L'\\');
    if (!tail) return 2;
    *tail = L'\0';
    swprintf(python, 32768, L"%ls\\runtime\\pythonw.exe", root);
    swprintf(command, 32768, L"\"%ls\" -B -I -m minecraft_studio", python);
    STARTUPINFOW startup = {0};
    PROCESS_INFORMATION child = {0};
    startup.cb = sizeof(startup);
    if (!CreateProcessW(python, command, NULL, NULL, FALSE, 0, NULL, root, &startup, &child)) {
        MessageBoxW(NULL, L"Windows could not start the included runtime. Extract the entire ZIP to a local folder and open MinecraftStudio.exe again.", L"Minecraft Studio", MB_OK | MB_ICONERROR);
        return 1;
    }
    CloseHandle(child.hThread);
    WaitForSingleObject(child.hProcess, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(child.hProcess, &code);
    CloseHandle(child.hProcess);
    if (code && code != 3) {
        MessageBoxW(NULL, L"Minecraft Studio closed unexpectedly. Check the log in %LOCALAPPDATA%\\MinecraftStudio or run Diagnose.cmd from the extracted folder.", L"Minecraft Studio", MB_OK | MB_ICONWARNING);
    }
    return code;
}
