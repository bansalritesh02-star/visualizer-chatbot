set autolist
set complete=enhance


# Questa aliases
alias spath 'set path=($MTI_HOME/linux_x86_64 $path)'
alias setplatform 'setenv PLATFORM linux_x86_64;setenv PLATFORM2 $PLATFORM'
alias setdumpdeps 'alias dumpdeps $MTI_HOME/../devapps/linux_x86_64/dumpdeps'
alias smain 'setenv MTI_HOME /bata/rbansal/mainline/modeltech;spath;setplatform;setdumpdeps'
alias smainag 'setenv MTI_HOME /bata/rbansal/mainline_vis_agentic/modeltech;spath;setplatform;setdumpdeps'

# Environment
setenv REQUESTS_CA_BUNDLE /etc/pki/tls/certs/ca-bundle.crt
setenv LM_LICENSE_FILE "1717@wv-lic-03.wv:1717@wv-lic-01.wv:1717@wv-lic-02:1717@wv-lic-04.wv:1717@wv-lic-05.wv"
setenv SALT_LICENSE_SERVER 1700@licsvr3:1700@licsvr4:1700@licsvr:1650@licsvr:5300@licsvr:1650@oemlicsvr:1717@wv-lic-03.wv.mentorg.com:1717@wv-lic-01.wv.mentorg.com:1717@wv-lic-toolworks.wv.mentorg.com
setenv PLATFORM linux_x86_64
setenv PLATFORM2 linux_x86_64
