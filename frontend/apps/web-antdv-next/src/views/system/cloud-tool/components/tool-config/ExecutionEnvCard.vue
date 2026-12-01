<script lang="ts" setup>
import type { BasicInfoState } from './types';

import {
  Card,
  Col,
  FormItem,
  Input,
  InputNumber,
  Row,
  Select,
  Switch,
  TextArea,
} from 'antdv-next';

import { envTypeOptions } from './types';

const props = defineProps<{
  basicInfo: BasicInfoState;
}>();

const splitLines = (value: string, trim = true) =>
  value
    .split('\n')
    .map((line) => (trim ? line.trim() : line))
    .filter(Boolean);
</script>

<template>
  <Card size="small" title="运行环境配置" class="env-config-card">
    <Row :gutter="16">
      <Col :span="8">
        <FormItem label="环境类型">
          <Select
            v-model:value="props.basicInfo.env_type"
            placeholder="选择运行环境"
            :options="envTypeOptions"
            allow-clear
            @change="() => (props.basicInfo.env_config = {})"
          />
        </FormItem>
      </Col>

      <!-- SIF 配置 -->
      <template v-if="props.basicInfo.env_type === 'sif'">
        <Col :span="16">
          <FormItem label="SIF 镜像路径">
            <Input
              v-model:value="props.basicInfo.env_config.image"
              placeholder="/path/to/container.sif"
            />
          </FormItem>
        </Col>
        <Col :span="24">
          <FormItem label="绑定目录 (每行一个，格式: /host:/container)">
            <TextArea
              :value="(props.basicInfo.env_config.bind_paths || []).join('\n')"
              :rows="2"
              placeholder="/data:/data&#10;/tmp:/tmp"
              @change="
                (e: Event) =>
                  (props.basicInfo.env_config.bind_paths = splitLines(
                    (e.target as HTMLTextAreaElement).value,
                  ))
              "
            />
          </FormItem>
        </Col>
        <Col :span="8">
          <FormItem label="使用 Docker 执行 SIF">
            <Switch v-model:checked="props.basicInfo.env_config.use_docker" />
          </FormItem>
        </Col>
        <template v-if="props.basicInfo.env_config.use_docker">
          <Col :span="16">
            <FormItem label="Docker 镜像">
              <Input
                v-model:value="props.basicInfo.env_config.docker_image"
                placeholder="quay.io/singularity/singularity:v3.11.4"
              />
            </FormItem>
          </Col>
          <Col :span="8">
            <FormItem label="容器内运行时 (可选)">
              <Input
                v-model:value="props.basicInfo.env_config.docker_runtime"
                placeholder="镜像 entrypoint 已是 singularity 时留空"
              />
            </FormItem>
          </Col>
          <Col :span="16">
            <FormItem label="Docker 参数 (每行一个)">
              <TextArea
                :value="
                  (props.basicInfo.env_config.docker_options || []).join('\n')
                "
                :rows="2"
                placeholder="按需填写，例如: --memory=4g"
                @change="
                  (e: Event) =>
                    (props.basicInfo.env_config.docker_options = splitLines(
                      (e.target as HTMLTextAreaElement).value,
                      false,
                    ))
                "
              />
            </FormItem>
          </Col>
        </template>
      </template>

      <!-- Docker 配置 -->
      <template v-else-if="props.basicInfo.env_type === 'docker'">
        <Col :span="16">
          <FormItem label="Docker 镜像">
            <Input
              v-model:value="props.basicInfo.env_config.image"
              placeholder="rocker/tidyverse:4.3.2"
            />
          </FormItem>
        </Col>
        <Col :span="24">
          <FormItem label="绑定目录 (每行一个，格式: /host:/container)">
            <TextArea
              :value="
                (
                  props.basicInfo.env_config.volumes ||
                  props.basicInfo.env_config.bind_paths ||
                  []
                ).join('\n')
              "
              :rows="2"
              placeholder="/data:/data:ro&#10;/tmp:/tmp"
              @change="
                (e: Event) => {
                  props.basicInfo.env_config.volumes = splitLines(
                    (e.target as HTMLTextAreaElement).value,
                  );
                  delete props.basicInfo.env_config.bind_paths;
                }
              "
            />
          </FormItem>
        </Col>
        <Col :span="16">
          <FormItem label="Docker 参数 (每行一个)">
            <TextArea
              :value="
                (props.basicInfo.env_config.docker_options || []).join('\n')
              "
              :rows="2"
              placeholder="按需填写，例如: --memory=4g"
              @change="
                (e: Event) =>
                  (props.basicInfo.env_config.docker_options = splitLines(
                    (e.target as HTMLTextAreaElement).value,
                    false,
                  ))
              "
            />
          </FormItem>
        </Col>
      </template>

      <!-- Conda 配置 -->
      <template v-else-if="props.basicInfo.env_type === 'conda'">
        <Col :span="8">
          <FormItem label="环境名称">
            <Input
              v-model:value="props.basicInfo.env_config.env_name"
              placeholder="bioinfo_env"
            />
          </FormItem>
        </Col>
        <Col :span="8">
          <FormItem label="Conda 路径 (可选)">
            <Input
              v-model:value="props.basicInfo.env_config.conda_path"
              placeholder="conda"
            />
          </FormItem>
        </Col>
      </template>

      <!-- System 配置 -->
      <template v-else-if="props.basicInfo.env_type === 'system'">
        <Col :span="16">
          <FormItem label="自定义可执行文件路径 (可选)">
            <Input
              v-model:value="props.basicInfo.env_config.executable"
              placeholder="/usr/bin/Rscript"
            />
          </FormItem>
        </Col>
      </template>

      <Col :span="8">
        <FormItem label="执行超时时间 (秒)">
          <InputNumber
            v-model:value="props.basicInfo.env_config.timeout"
            :min="10"
            :max="86400"
            style="width: 100%"
            placeholder="默认 600"
          />
        </FormItem>
      </Col>
    </Row>
  </Card>
</template>
