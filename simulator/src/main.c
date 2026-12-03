/* Zephyr application-side HTTPS and MQTT5 checks. MIT. Assisted-by: Briar */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include "tls_host.h"

static unsigned passed, failed, errors;
static void verdict(const char *test, int result)
{
 const char *status = result == 0 ? "PASS" : result == 1 ? "FAIL" : "ERROR";
 if (!result) passed++; else if (result == 1) failed++; else errors++;
 printk("SIM_RESULT %s %s\n", status, test);
}
static int exact(void *buffer, size_t length)
{
 size_t done = 0;
 while (done < length) { int n = lab_read((char *)buffer+done, length-done); if (n <= 0) return -1; done += n; }
 return 0;
}
static size_t string(uint8_t *buffer, const char *value)
{
 size_t n = strlen(value); buffer[0] = n >> 8; buffer[1] = n;
 memcpy(buffer+2, value, n); return n+2;
}
static int send_packet(uint8_t type, const uint8_t *body, size_t length)
{
 uint8_t header[5]; size_t n = 1, remaining = length;
 header[0] = type;
 do { uint8_t b = remaining % 128; remaining /= 128; header[n++] = b | (remaining ? 128 : 0); } while (remaining && n < 5);
 return lab_write(header, n) || lab_write(body, length) ? -1 : 0;
}
static int receive(uint8_t *type, uint8_t *body, size_t *length)
{
 uint8_t b; size_t value = 0, scale = 1;
 if (exact(type, 1)) return -1;
 for (unsigned i = 0; i < 4; i++) {
  if (exact(&b, 1)) return -1;
  value += (b & 127) * scale;
  if (!(b & 128)) { if (value > *length) return -1; *length = value; return exact(body, value); }
  scale *= 128;
 }
 return -1;
}
static int mqtt_connect(const struct lab_config *config, int bad_password)
{
 uint8_t b[1024] = {0,4,'M','Q','T','T',5,0xc2,0,20,0}, type;
 size_t n = 11;
 n += string(b+n, config->topic+4);
 n += string(b+n, config->user);
 n += string(b+n, bad_password ? "intentionally-wrong-pqc-sim-password" : config->password);
 if (bad_password && !strcmp(config->password, "intentionally-wrong-pqc-sim-password")) return -1;
 if (send_packet(0x10,b,n)) return -1;
 n = sizeof(b);
 if (receive(&type,b,&n) || type != 0x20 || n < 3 || b[0] != 0) return -1;
 if (bad_password) return b[1] == 0x86 || b[1] == 0x87 ? 0 : 1;
 return b[1] == 0 ? 0 : 1;
}
static int mqtt(const struct lab_config *config, int mode)
{
 static const char payload[] = "Zephyr native_sim MQTT5 QoS1 PQC test";
 uint8_t b[1024], type; size_t n;
 int connected = lab_connect(config,config->mqtt_port,PQC);
 if (connected) return -1;
 int result = mqtt_connect(config,mode == 1);
 if (result || mode == 1) return result;
 if (!mode) {
  b[0]=0; b[1]=1; b[2]=0;
  n=3+string(b+3,config->topic); b[n++]=1;
  if (send_packet(0x82,b,n)) return -1;
  n=sizeof(b);
  if (receive(&type,b,&n)) return -1;
  if (type != 0x90 || n != 4 || b[0] || b[1] != 1 || b[2] || b[3] != 1) return 1;
 }
 const char *topic = mode == 2 ? "forbidden/pqc-sim" : config->topic;
 n=string(b,topic); b[n++]=0; b[n++]=2; b[n++]=0;
 memcpy(b+n,payload,sizeof(payload)-1); n+=sizeof(payload)-1;
 if (send_packet(0x32,b,n)) return -1;
 int published=0,received=0;
 for (int i=0;i<4;i++) {
  n=sizeof(b);
  if (receive(&type,b,&n)) return -1;
  if (type == 0x40) {
   if (n<2 || b[0] || b[1]!=2) return 1;
   if (mode == 2) return n>=3 && b[2]==0x87 ? 0 : 1;
   if (n>=3 && b[2]!=0) return 1;
   published=1;
  } else if (type == 0x32 && !mode) {
   if (n<5) return 1;
   size_t t=((size_t)b[0]<<8)|b[1], offset=2+t;
   if (t!=strlen(topic) || offset+3>n || memcmp(b+2,topic,t)) return 1;
   uint8_t ack[2]={b[offset],b[offset+1]}; offset+=2;
   size_t properties=0,scale=1; unsigned v;
   for (v=0;v<4;v++) {
    if (offset>=n) return 1;
    uint8_t p=b[offset++]; properties+=(p&127)*scale;
    if (!(p&128)) break;
    scale*=128;
   }
   if (v==4 || properties>n-offset) return 1;
   offset+=properties;
   if (n-offset!=sizeof(payload)-1 || memcmp(b+offset,payload,sizeof(payload)-1)) return 1;
   if (send_packet(0x40,ack,sizeof(ack))) return -1;
   received=1;
  } else return 1;
  if (published && received) { send_packet(0xe0,NULL,0); return 0; }
 }
 return 1;
}
static int https(const struct lab_config *config)
{
 char request[512],response[4096]; size_t used=0;
 if (lab_connect(config,config->https_port,PQC)) return -1;
 int length=snprintf(request,sizeof(request),"GET / HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n\r\n",config->host);
 if (length<0 || (size_t)length>=sizeof(request) || lab_write(request,length)) return -1;
 while (used<sizeof(response)-1) {
  int n=lab_read(response+used,sizeof(response)-1-used);
  if (n<0) return -1;
  if (!n) break;
  used+=n; response[used]=0;
  char *body=strstr(response,"\r\n\r\n");
  if (body && strstr(body+4,"PQC lab: TLS 1.3"))
   return strncmp(response,"HTTP/1.1 200 ",13) && strncmp(response,"HTTP/1.0 200 ",13) ? 1 : 0;
 }
 return 1;
}
int main(void)
{
 struct lab_config config;
 printk("Zephyr application tests; TLS is HOST OFFLOAD, not embedded TLS\n");
 if (lab_init(&config)) { printk("SIM_SETUP ERROR configuration, credentials or OpenSSL unavailable\n"); lab_exit(2); return 2; }
 verdict("https-pqc-transfer",https(&config)); lab_close();
 verdict("mqtt-pqc-round-trip",mqtt(&config,0)); lab_close();
 verdict("mqtt-bad-password",mqtt(&config,1)); lab_close();
 verdict("mqtt-forbidden-publish",mqtt(&config,2)); lab_close();
 const char *names[2][3]={{"https-classical-group","https-classical-signature","https-tls12"},
                         {"mqtt-classical-group","mqtt-classical-signature","mqtt-tls12"}};
 for (int endpoint=0;endpoint<2;endpoint++) for (int profile=1;profile<=3;profile++) {
  int result=lab_connect(&config,endpoint ? config.mqtt_port : config.https_port,profile);
  verdict(names[endpoint][profile-1],result==1 ? 0 : result==0 ? 1 : -1); lab_close();
 }
 memset(config.password,0,sizeof(config.password));
 printk("SIM_SUMMARY PASS=%u FAIL=%u ERROR=%u\n",passed,failed,errors);
 lab_exit(errors ? 2 : failed ? 1 : 0);
 return 2;
}
