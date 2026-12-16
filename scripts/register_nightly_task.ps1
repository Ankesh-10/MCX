# Research tool for personal use, not investment advice.
#
# One-time registration of the nightly MCX research update in Windows Task Scheduler.
# Run it once by double-clicking register_task.bat in the project root.
#
#   register_task.bat            register (or replace) the task
#   register_task.bat -DryRun    show what would be registered; changes nothing
#   register_task.bat -Remove    remove the task (data and logs are not touched)
#
# What it sets up: update.bat runs at 08:00, 14:00 and 20:30 and at every sign-in.
# Times are local clock times; the PC is set to India Standard Time.
# No account secret is asked for, stored or handled: the task runs as the current
# user, only while that user is signed in (a locked screen counts). If the PC was
# off or asleep at a start time, the task runs as soon as it can after that
# (next sign-in or wake). It runs on battery, waits for a network, never starts a
# second copy while one is running, and is stopped after 1 hour.

param(
    [string[]]$Times = @('08:00', '14:00', '20:30'),
    [string]$TaskName = 'MCX Research nightly update',
    [switch]$Remove,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'

if ($Remove -and $DryRun) {
    # -DryRun never changes anything, even together with -Remove (02-REVIEW IN-07)
    $existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($null -eq $existing) {
        Write-Host "DRY RUN: no task named '$TaskName' is registered; -Remove would do nothing."
    } else {
        Write-Host "DRY RUN: -Remove would remove the task '$TaskName'. Nothing was changed."
    }
    exit 0
}

if ($Remove) {
    $existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($null -eq $existing) {
        Write-Host "No task named '$TaskName' is registered. Nothing to remove."
    } else {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "Removed the task '$TaskName'."
    }
    Write-Host 'Your data and logs are untouched.'
    return
}

$root = Split-Path -Parent $PSScriptRoot
$bat = Join-Path $root 'update.bat'
if (-not (Test-Path -LiteralPath $bat)) { throw "update.bat not found at $bat" }
if ($root.Contains('&')) {
    # cmd.exe would split the command at '&' (02-REVIEW IN-07)
    Write-Host "The project folder path contains '&', which the task command line cannot carry: $root"
    Write-Host 'Move or rename the folder so its path has no ampersand, then run this again.'
    exit 1
}

$user = "$env:USERDOMAIN\$env:USERNAME"

# cmd /c quoting: the whole command is wrapped in one more pair of quotes so a path with spaces works.
$argument = '/c ""' + $bat + '" --started-by scheduler"'
$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument $argument -WorkingDirectory $root

$triggers = @($Times | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ })
$triggers += New-ScheduledTaskTrigger -AtLogOn -User $user

$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -RunOnlyIfNetworkAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1)

$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

$description = 'MCX research update (08:00, 14:00, 20:30 IST and at log-on). Research tool for personal use, not investment advice.'

if ($DryRun) {
    $task = New-ScheduledTask -Action $action -Trigger $triggers -Settings $settings -Principal $principal -Description $description
    Write-Host "DRY RUN: nothing is registered. Task name: $TaskName"
    Write-Host "Runs as: $($task.Principal.UserId) (LogonType $($task.Principal.LogonType), RunLevel $($task.Principal.RunLevel))"
    Write-Host "Action:  $($task.Actions[0].Execute) $($task.Actions[0].Arguments)"
    Write-Host "Start in: $($task.Actions[0].WorkingDirectory)"
    Write-Host 'Triggers:'
    foreach ($t in $task.Triggers) {
        if ($t.CimClass.CimClassName -eq 'MSFT_TaskLogonTrigger') {
            Write-Host "  - at log-on of $($t.UserId)"
        } else {
            Write-Host ("  - daily at {0}" -f ([datetime]$t.StartBoundary).ToString('HH:mm'))
        }
    }
    Write-Host 'Settings:'
    Write-Host "  StartWhenAvailable:         $($task.Settings.StartWhenAvailable)"
    Write-Host "  DisallowStartIfOnBatteries: $($task.Settings.DisallowStartIfOnBatteries)"
    Write-Host "  StopIfGoingOnBatteries:     $($task.Settings.StopIfGoingOnBatteries)"
    Write-Host "  RunOnlyIfNetworkAvailable:  $($task.Settings.RunOnlyIfNetworkAvailable)"
    Write-Host "  MultipleInstances:          $($task.Settings.MultipleInstances)"
    Write-Host "  ExecutionTimeLimit:         $($task.Settings.ExecutionTimeLimit)"
    Write-Host 'Research tool for personal use, not investment advice.'
    exit 0
}

try {
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $triggers -Settings $settings `
        -Principal $principal -Description $description -Force | Out-Null
} catch {
    Write-Host "Could not register the task: $($_.Exception.Message)"
    Write-Host 'If it says "Access is denied", right-click register_task.bat and choose "Run as administrator".'
    Write-Host 'The task itself still runs as you, without administrator rights.'
    exit 1
}

Write-Host "Registered the task '$TaskName'."
Get-ScheduledTask -TaskName $TaskName | Get-ScheduledTaskInfo | Format-List TaskName, LastRunTime, LastTaskResult, NextRunTime
$state = (Get-ScheduledTask -TaskName $TaskName).State
Write-Host "State: $state"
Write-Host "Each run writes a start and an end line to: $(Join-Path $root 'logs\update.log')"
Write-Host 'Research tool for personal use, not investment advice.'
