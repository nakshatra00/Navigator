// A small Windows file for a PC that has internet and can open this site. Double-clicked, it downloads the files
// the server lists from AMFI and uploads them to the server. Browsers cannot do this: AMFI does not let other sites read its files.
export const isLocal = hostname => ['localhost', '127.0.0.1', '[::1]'].includes(hostname)

export function updateButton(origin) {
  if (!/^https?:\/\/[\w.:[\]-]+$/.test(origin)) throw new Error('Unexpected server address.')
  // One line for cmd.exe: single quotes only, and no percent signs.
  const steps = [
    `$ErrorActionPreference='Stop'`, `$ProgressPreference='SilentlyContinue'`, `$server='${origin}'`,
    `[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12`,
    `$web=[Net.WebRequest]::DefaultWebProxy`, `if($web){$web.Credentials=[Net.CredentialCache]::DefaultCredentials}`,
    `$dir=Join-Path $env:TEMP ('navigator-'+[guid]::NewGuid())`, `$null=New-Item -ItemType Directory $dir`,
    `try{[Net.WebRequest]::DefaultWebProxy=$null`, // the server is on the office network, AMFI may be behind a proxy
    `$list=(Invoke-RestMethod ($server+'/api/bootstrap')).downloads`,
    `[Net.WebRequest]::DefaultWebProxy=$web`, `$files=@()`, `$all=Join-Path $dir 'all'`, `$out=[IO.File]::Create($all)`,
    `try{foreach($item in $list){$name=$item.kind+' file '+($files.Count+1)`, `Write-Host ('Downloading '+$name+' from AMFI...')`,
    `$path=Join-Path $dir $name`, `Invoke-WebRequest -UseBasicParsing -TimeoutSec 300 $item.url -OutFile $path`,
    `$in=[IO.File]::OpenRead($path)`, `try{$in.CopyTo($out)}finally{$in.Close()}`,
    `$files+='[\\u0022'+$name+'\\u0022,'+(Get-Item $path).Length+']'`, `Start-Sleep 3}}finally{$out.Close()}`,
    `Write-Host 'Updating the server. This can take a few minutes...'`, `[Net.WebRequest]::DefaultWebProxy=$null`,
    `$token=(Invoke-RestMethod ($server+'/api/security-token')).csrf_token`,
    `$names=[Uri]::EscapeDataString([regex]::Unescape('['+($files -join ',')+']'))`,
    `$done=Invoke-RestMethod ($server+'/api/updates/upload') -Method Post -InFile $all -ContentType 'application/octet-stream' -TimeoutSec 1800 -Headers @{'X-Navdb-Token'=$token;'X-Files'=$names}`,
    `if($done.errors){throw ($done.errors -join ' ')}`,
    `Write-Host ('Done. New values: NAV '+$done.summary.nav.added+', TER '+$done.summary.ter.added+'.') -ForegroundColor Green}`,
  ]
  const failed = `catch{$why=$_.ErrorDetails.Message;if(-not $why){$why=$_.Exception.Message};Write-Host ('Not updated: '+$why) -ForegroundColor Red}finally{Remove-Item -Recurse -Force $dir}`
  return ['@echo off', 'title Update NAVigator', `powershell -NoProfile -Command "${steps.join(';')}${failed}"`, 'pause', ''].join('\r\n')
}
