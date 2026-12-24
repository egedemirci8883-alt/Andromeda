module crc16_ccitt (
    input  wire        clk,
    input  wire        rst,
    input  wire        init,
    input  wire        valid_in,
    input  wire [7:0]  data_in,
    output reg  [15:0] crc_out
);

    reg [15:0] next_crc;
    integer b;

    always @* begin
        next_crc = init ? 16'hFFFF : crc_out;
        for (b = 7; b >= 0; b = b - 1) begin
            if (next_crc[15] ^ data_in[b])
                next_crc = {next_crc[14:0], 1'b0} ^ 16'h1021;
            else
                next_crc = {next_crc[14:0], 1'b0};
        end
    end

    always @(posedge clk) begin
        if (rst) begin
            crc_out <= 16'hFFFF;
        end else if (valid_in) begin
            crc_out <= next_crc;
        end else if (init) begin
            crc_out <= 16'hFFFF;
        end
    end

endmodule
