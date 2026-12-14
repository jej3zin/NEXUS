import { authorizeInput, verifyInput, watchInput } from "./localInputGuard";

// Subset of Web Bluetooth used by the Environmental Sensing adapter.
type SensorService = {
  getCharacteristic(id: number): Promise<{ readValue(): Promise<DataView> }>;
};
type SensorConnection = {
  connected: boolean;
  connect(): Promise<SensorConnection>;
  disconnect(): void;
  getPrimaryService(id: number): Promise<SensorService>;
};
type SensorChooser = {
  requestDevice(options: { filters: { services: number[] }[] }): Promise<{ gatt?: SensorConnection }>;
};

export function sensorChooser(): SensorChooser | undefined {
  return window.isSecureContext
    ? (navigator as Navigator & { bluetooth?: SensorChooser }).bluetooth
    : undefined;
}

const environmentalSensing = 0x181a;
const temperature = 0x2a6e;
const humidity = 0x2a6f;

async function measurement(service: SensorService, characteristic: number) {
  try {
    const channel = await service.getCharacteristic(characteristic);
    const value = await channel.readValue();
    if (value.byteLength !== 2) throw new Error("Formato de leitura inesperado.");
    const raw = characteristic === temperature ? value.getInt16(0, true) : value.getUint16(0, true);
    if (characteristic === temperature ? raw < -27315 : raw > 10000) return null;
    return raw / 100;
  } catch (error) {
    if (error instanceof DOMException && error.name === "NotFoundError") return null;
    throw error;
  }
}

export async function readEnvironment(chooser: SensorChooser, request: AbortController) {
  const signal = request.signal;
  const device = await chooser.requestDevice({ filters: [{ services: [environmentalSensing] }] });
  signal.throwIfAborted();
  const gatt = device.gatt;
  if (!gatt) throw new Error("Serviço Bluetooth indisponível.");
  const action = "sensor.environment.read";
  const observation = await authorizeInput(action);
  signal.throwIfAborted();
  const revoke = () => request.abort(new Error("Leitura interrompida pelo Guardian."));
  const stopWatching = watchInput(action, observation, revoke);
  const limit = window.setTimeout(() => request.abort(new Error("Tempo de leitura esgotado.")), 15000);
  const disconnect = () => { if (gatt.connected) gatt.disconnect(); };
  signal.addEventListener("abort", disconnect, { once: true });
  function bounded<T>(operation:Promise<T>):Promise<T>{
    return new Promise<T>((resolve,reject)=>{
      const abort=()=>reject(signal.reason);
      signal.addEventListener("abort",abort,{once:true});
      operation.then(resolve,reject).finally(()=>{
        signal.removeEventListener("abort",abort);
      });
      if(signal.aborted)abort();
    });
  }

  try {
    const connection=gatt.connect();

    void connection.then(()=>{
      if(signal.aborted)disconnect();
    },()=>{});

    await bounded(connection);
    signal.throwIfAborted();
    const service = await bounded(gatt.getPrimaryService(environmentalSensing));
    const celsius = await bounded(measurement(service, temperature));
    signal.throwIfAborted();
    const percent = await bounded(measurement(service, humidity));
    signal.throwIfAborted();
    if (celsius === null && percent === null) throw new Error("Sensor sem medição compatível.");
    if (!await verifyInput(action, observation)) revoke();
    signal.throwIfAborted();
    return { celsius, percent };
  } finally {
    window.clearTimeout(limit);
    stopWatching();
    signal.removeEventListener("abort", disconnect);
    disconnect();
  }
}
