/* Deterministic transport fixture for the actual application C parser. MIT. */
#include "tls_host.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
static uint8_t bytes[1024];
static size_t length, offset;
static int mqtt_connection;
static int fault(const char *name)
{
 const char *value=getenv("PQC_SIM_FIXTURE");
 return value && !strcmp(value,name);
}
int lab_init(struct lab_config *config)
{
 memset(config,0,sizeof(*config));
 strcpy(config->host,"mqtt.example.test"); strcpy(config->user,"test");
 strcpy(config->password,"fixture-only"); strcpy(config->topic,"lab/pqc-sim/offline");
 config->https_port=8090; config->mqtt_port=8890;
 return 0;
}
int lab_connect(const struct lab_config *config,unsigned port,enum tls_profile profile)
{
 offset=0; length=0;
 if (fault("network-error")) return -1;
 if (profile!=PQC) return fault("classical-accepted") ? 0 : 1;
 if (port==8090) {
  const char *response="HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n\r\nPQC lab: TLS 1.3";
  length=strlen(response); memcpy(bytes,response,length); return 0;
 }
 mqtt_connection++;
 uint8_t connack[]={0x20,3,0,0,0};
 if (mqtt_connection==2) connack[3]=0x86;
 memcpy(bytes,connack,sizeof(connack)); length=sizeof(connack);
 if (mqtt_connection==1) {
  const uint8_t suback[]={0x90,4,0,1,0,1};
  memcpy(bytes+length,suback,sizeof(suback));length+=sizeof(suback);
  const char *payload="Zephyr native_sim MQTT5 QoS1 PQC test";
  size_t topic=strlen(config->topic), body=2+topic+2+1+strlen(payload);
  bytes[length++]=0x32; bytes[length++]=body;
  bytes[length++]=0; bytes[length++]=topic;
  memcpy(bytes+length,config->topic,topic);length+=topic;
  bytes[length++]=0;bytes[length++]=10;bytes[length++]=0;
  memcpy(bytes+length,payload,strlen(payload));
  if (fault("wrong-payload")) bytes[length]='X';
  length+=strlen(payload);
 }
 const uint8_t puback[]={0x40,3,0,2, mqtt_connection==3 ? 0x87 : 0};
 memcpy(bytes+length,puback,sizeof(puback));length+=sizeof(puback);
 return 0;
}
int lab_read(void *buffer,size_t size)
{
 size_t available=length-offset;
 if (size>3) size=3; /* Always fragment the input. */
 if (size>available) size=available;
 memcpy(buffer,bytes+offset,size);offset+=size;
 return size;
}
int lab_write(const void *buffer,size_t size) { (void)buffer;(void)size;return 0; }
void lab_close(void) {}
void lab_exit(int status) { exit(status); }
