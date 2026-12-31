/* Small per-user Windows launcher. Keep speech text out of cmd.exe and
 * preserve the caller's working directory, standard handles and exit code. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <wchar.h>

#define CAP 32768

int main(void) {
    static wchar_t self[CAP], config[CAP], target[CAP], command[CAP];
    DWORD length = GetModuleFileNameW(NULL, self, CAP);
    if (length < 5 || length >= CAP) return 1;
    wcscpy(config, self);
    wcscpy(config + length - 4, L".ini");
    DWORD size = GetPrivateProfileStringW(L"SonoraCLI", L"Target", L"", target, CAP, config);
    if (!size || size >= CAP - 1 || !_wcsicmp(self, target) ||
        GetFileAttributesW(target) == INVALID_FILE_ATTRIBUTES) {
        fputs("Reinstall the sonora command in Sonora Settings.\n", stderr);
        return 1;
    }

    // Replace argv[0] only. Do not split, reinterpret or requote the arguments.
    const wchar_t *args = GetCommandLineW();
    BOOL quoted = FALSE;
    while (*args && (quoted || (*args != L' ' && *args != L'\t'))) {
        if (*args == L'"') quoted = !quoted;
        ++args;
    }
    if (size + wcslen(args) + 3 > CAP) {
        fputs("Command line too long. Use --file for long text.\n", stderr);
        return 1;
    }
    swprintf(command, CAP, L"\"%ls\"%ls", target, args);
    STARTUPINFOW startup = {0};
    startup.cb = sizeof(startup);
    // Pass pipes and files explicitly to the windowed application.
    startup.dwFlags = STARTF_USESTDHANDLES;
    startup.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
    startup.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE);
    startup.hStdError = GetStdHandle(STD_ERROR_HANDLE);
    PROCESS_INFORMATION child = {0};
    if (!CreateProcessW(target, command, NULL, NULL, TRUE, 0, NULL, NULL, &startup, &child)) {
        fprintf(stderr, "Failed to launch Sonora (Windows error %lu).\n", GetLastError());
        return 1;
    }
    CloseHandle(child.hThread);
    DWORD code = 1;
    if (WaitForSingleObject(child.hProcess, INFINITE) == WAIT_OBJECT_0)
        GetExitCodeProcess(child.hProcess, &code);
    CloseHandle(child.hProcess);
    return (int)code;
}
