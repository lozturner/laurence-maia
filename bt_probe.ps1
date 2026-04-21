Write-Host '=== BT SERVICES ==='
Get-Service -Name bthserv,BTAGService -ErrorAction SilentlyContinue | Format-Table -AutoSize

Write-Host '=== ACTIVE BT RADIOS (present + working) ==='
Get-PnpDevice -Class Bluetooth -PresentOnly -ErrorAction SilentlyContinue |
    Where-Object { $_.FriendlyName -match 'Radio|Adapter' } |
    Select-Object Status,FriendlyName,InstanceId | Format-Table -AutoSize -Wrap

Write-Host '=== ALL PRESENT BT DEVICES ==='
Get-PnpDevice -Class Bluetooth -PresentOnly -ErrorAction SilentlyContinue |
    Select-Object Status,FriendlyName | Format-Table -AutoSize

Write-Host '=== PRESENT HID DEVICES (BT origin) ==='
Get-PnpDevice -Class HIDClass -PresentOnly -ErrorAction SilentlyContinue |
    Where-Object { $_.InstanceId -match 'BTH' } |
    Select-Object Status,FriendlyName,InstanceId | Format-Table -AutoSize -Wrap

Write-Host '=== WIN BT API RADIO LIST ==='
try {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() |
        Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
    function Await($WinRtTask, $ResultType) {
        $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
        $netTask = $asTask.Invoke($null, @($WinRtTask))
        $netTask.Wait(-1) | Out-Null
        $netTask.Result
    }
    [Windows.Devices.Radios.Radio,Windows.Devices.Radios,ContentType=WindowsRuntime] | Out-Null
    $radios = Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
    $radios | ForEach-Object { [pscustomobject]@{ Name=$_.Name; Kind=$_.Kind; State=$_.State } } | Format-Table -AutoSize
} catch { Write-Host "Radio API failed: $_" }
